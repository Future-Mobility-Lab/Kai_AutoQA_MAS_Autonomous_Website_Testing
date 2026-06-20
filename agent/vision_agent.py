import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from dotenv import load_dotenv, find_dotenv
load_dotenv(find_dotenv(filename=".env", raise_error_if_not_found=True))
from openai import OpenAI
from agent.output_schema.test_execution_schema import VisualBug
from pydantic import BaseModel
import base64
import traceback
import json

# Initialize clients - will be created when needed based on provider
_vision_client_openai = None
_vision_client_gemini = None
_vision_client_anthropic = None  # [CLAUDE]

def _get_openai_client():
    global _vision_client_openai
    if _vision_client_openai is None:
        _vision_client_openai = OpenAI()
    return _vision_client_openai

def _get_gemini_client():
    global _vision_client_gemini
    if _vision_client_gemini is None:
        try:
            from google import genai
            from google.genai import types
            _vision_client_gemini = genai.Client()
        except ImportError:
            raise ImportError("google-genai package not installed. Install it with: pip install google-genai")
    return _vision_client_gemini

def _get_anthropic_client():  # [CLAUDE]
    global _vision_client_anthropic
    if _vision_client_anthropic is None:
        import anthropic
        _vision_client_anthropic = anthropic.Anthropic()
    return _vision_client_anthropic

class VisualBugAnalysis(BaseModel):
    """Container for visual bug analysis results"""
    visual_bugs: list[VisualBug]

VISION_ANALYSIS_PROMPT = """
You are a senior Quality Assurance engineer performing visual inspection of web application screenshots.

**CRITICAL: IGNORE OVERLAY ELEMENTS**
These screenshots contain colored rectangular overlays with numbers/IDs that are used for browser automation.
DO NOT flag these overlays as bugs - they are testing tools, not part of the actual UI.
Examples of what to IGNORE:
- Colored boxes/rectangles with numbers (red, green, blue boxes)
- Element ID tags or labels overlaid on the page
- Any numbered markers or automation indicators

Additionally, DO NOT report standard cookie consent banners, permission requests, or privacy pop-ups as bugs. These elements should always be ignored, regardless of their appearance, unless specifically instructed to inspect them in the future. They are standard parts of web applications and not considered defects for the purposes of this inspection.

**YOUR TASK:**
Carefully inspect the actual website UI for visual defects such as:
- Typos or text errors
- Misaligned elements or broken layouts
- Broken or missing images
- Poor color contrast or accessibility issues
- Inconsistent styling or spacing
- Incorrect formatting
- Missing or incorrect text
- Visual glitches or rendering problems

**SEVERITY CLASSIFICATION:**
Use this strict matrix for severity ratings:
- 1 (Critical): Prevents basic use or causes data loss (crashes, unreachable pages, data corruption)
- 2 (Major): Core features broken, high business impact (form failures, broken navigation, checkout errors)
- 3 (Moderate): Non-critical functionality affected (wrong errors, filters not working, alignment issues)
- 4 (Minor): Small usability/text issues (typos, misaligned elements, missing tooltips)
- 5 (Cosmetic): Purely visual imperfections (color mismatches, low-res icons, font inconsistencies)

**OUTPUT REQUIREMENTS:**
- Provide a short, descriptive name for each bug
- Include detailed description of the visual issue
- Specify expected vs actual outcome
- Report each unique defect only once
- If no visual defects found (excluding overlays), return empty list
- Be concise, factual, and professional

Remember: Focus ONLY on the actual website UI, not the automation overlay elements!
"""

def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")

def analyse_screenshots_for_visual_bugs(screenshot_paths: list[str], provider: str = "openai") -> tuple[list[VisualBug], dict]:
    """
    Analyze screenshots using vision model to detect visual bugs.
    
    Args:
        screenshot_paths: List of paths to screenshot files
        provider: LLM provider to use ("openai" or "gemini")
        
    Returns:
        Tuple of (list of VisualBug objects, token usage dict)
    """
    token_usage = {
        "total_tokens": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0
    }
    
    if not screenshot_paths:
        print("No screenshots to analyze")
        return [], token_usage
    
    print(f"\n🔍 Analyzing {len(screenshot_paths)} screenshots for visual bugs...")
    
    # Build content with prompt and all screenshots
    content = [
        {
            "type": "text",
            "text": VISION_ANALYSIS_PROMPT
        }
    ]
    
    # Add each screenshot with its step number context
    for idx, path in enumerate(screenshot_paths, start=1):
        try:
            base64_image = encode_image(path)
            content.append({
                "type": "text",
                "text": f"\n--- Screenshot {idx} (Step {idx}) ---"
            })
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{base64_image}",
                },
            })
        except Exception as e:
            print(f"⚠️ Warning: Could not encode screenshot {idx}: {str(e)}")
            continue

    # Send to vision model for analysis (OpenAI or Gemini)
    try:
        if provider.lower() == "gemini":
            # Use Gemini for analysis
            from google.genai import types
            
            gemini_client = _get_gemini_client()
            
            # Build Gemini content with prompt and images
            gemini_contents = [VISION_ANALYSIS_PROMPT]
            
            # Add each screenshot
            for idx, path in enumerate(screenshot_paths, start=1):
                try:
                    with open(path, 'rb') as f:
                        image_bytes = f.read()
                    
                    # Determine MIME type from file extension
                    mime_type = "image/png"  # Default to PNG
                    if path.lower().endswith('.jpg') or path.lower().endswith('.jpeg'):
                        mime_type = "image/jpeg"
                    elif path.lower().endswith('.png'):
                        mime_type = "image/png"
                    
                    gemini_contents.append(f"\n--- Screenshot {idx} (Step {idx}) ---")
                    gemini_contents.append(
                        types.Part.from_bytes(
                            data=image_bytes,
                            mime_type=mime_type,
                        )
                    )
                except Exception as e:
                    print(f"⚠️ Warning: Could not load screenshot {idx} for Gemini: {str(e)}")
                    continue
            
            # Use Gemini's structured output with response_schema
            response_obj = gemini_client.models.generate_content(
                model='gemini-2.5-flash',
                contents=gemini_contents,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": VisualBugAnalysis,
                }
            )
            
            # Gemini returns the structured output directly
            # Parse the response text as JSON and validate with Pydantic
            response_text = response_obj.text if hasattr(response_obj, 'text') else str(response_obj)
            response_data = json.loads(response_text)
            result = VisualBugAnalysis(**response_data)
            
            # Gemini token usage
            if hasattr(response_obj, 'usage_metadata'):
                usage_meta = response_obj.usage_metadata
                token_usage["prompt_tokens"] = getattr(usage_meta, 'prompt_token_count', 0)
                token_usage["completion_tokens"] = getattr(usage_meta, 'candidates_token_count', 0)
                token_usage["total_tokens"] = token_usage["prompt_tokens"] + token_usage["completion_tokens"]
            
            # Create a mock response-like object for compatibility
            class MockChoice:
                def __init__(self, parsed_result):
                    self.finish_reason = 'stop'
                    self.message = type('obj', (object,), {'parsed': parsed_result, 'refusal': None})()
            
            class MockResponse:
                def __init__(self, parsed_result):
                    self.choices = [MockChoice(parsed_result)]
                    self.usage = type('obj', (object,), {
                        'total_tokens': token_usage["total_tokens"],
                        'prompt_tokens': token_usage["prompt_tokens"],
                        'completion_tokens': token_usage["completion_tokens"]
                    })()
            
            response = MockResponse(result)
        elif provider.lower() == "claude":  # [CLAUDE] Anthropic Claude branch
            anthropic_client = _get_anthropic_client()

            # Build Anthropic multimodal content
            anthropic_content = [{"type": "text", "text": VISION_ANALYSIS_PROMPT}]
            for idx, path in enumerate(screenshot_paths, start=1):
                try:
                    with open(path, 'rb') as f:
                        image_bytes = f.read()
                    mime_type = "image/jpeg" if path.lower().endswith(('.jpg', '.jpeg')) else "image/png"
                    anthropic_content.append({"type": "text", "text": f"\n--- Screenshot {idx} (Step {idx}) ---"})
                    anthropic_content.append({
                        "type": "image",
                        "source": {"type": "base64", "media_type": mime_type, "data": base64.b64encode(image_bytes).decode("utf-8")}
                    })
                except Exception as e:
                    print(f"⚠️ Warning: Could not load screenshot {idx} for Claude: {str(e)}")
                    continue
            anthropic_content.append({"type": "text", "text": f"\nRespond ONLY with valid JSON matching this schema: {VisualBugAnalysis.model_json_schema()}"})

            claude_response = anthropic_client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                messages=[{"role": "user", "content": anthropic_content}]
            )

            # Token usage
            token_usage["prompt_tokens"] = claude_response.usage.input_tokens
            token_usage["completion_tokens"] = claude_response.usage.output_tokens
            token_usage["total_tokens"] = claude_response.usage.input_tokens + claude_response.usage.output_tokens

            # Parse JSON response
            response_text = claude_response.content[0].text
            response_data = json.loads(response_text)
            result = VisualBugAnalysis(**response_data)

            class MockChoice:
                def __init__(self, parsed_result):
                    self.finish_reason = 'stop'
                    self.message = type('obj', (object,), {'parsed': parsed_result, 'refusal': None})()
            class MockResponse:
                def __init__(self, parsed_result):
                    self.choices = [MockChoice(parsed_result)]
            response = MockResponse(result)
        else:
            # Use OpenAI for analysis
            vision_agent_client = _get_openai_client()
            response = vision_agent_client.beta.chat.completions.parse(
                model="gpt-5-mini",  # Use GPT-4 Vision
                messages=[
                    {
                        "role": "user",
                        "content": content
                    }
                ],
                response_format=VisualBugAnalysis
            )
            
            # Extract token usage from OpenAI response
            if hasattr(response, 'usage'):
                usage = response.usage
                if hasattr(usage, 'total_tokens'):
                    token_usage["total_tokens"] = usage.total_tokens or 0
                if hasattr(usage, 'prompt_tokens'):
                    token_usage["prompt_tokens"] = usage.prompt_tokens or 0
                if hasattr(usage, 'completion_tokens'):
                    token_usage["completion_tokens"] = usage.completion_tokens or 0
            # Also try to get usage from data array if available
            if hasattr(response, 'data') and response.data and len(response.data) > 0:
                first_data = response.data[0]
                if hasattr(first_data, 'usage'):
                    usage = first_data.usage
                    if hasattr(usage, 'total_tokens'):
                        token_usage["total_tokens"] = usage.total_tokens or 0
                    if hasattr(usage, 'prompt_tokens'):
                        token_usage["prompt_tokens"] = usage.prompt_tokens or 0
                    if hasattr(usage, 'completion_tokens'):
                        token_usage["completion_tokens"] = usage.completion_tokens or 0
        
        # Check if response has choices
        if not response.choices or len(response.choices) == 0:
            print("❌ Visual Analysis Failed: No response choices returned from API")
            return [], token_usage
        
        choice = response.choices[0]
        
        # Check finish reason
        if choice.finish_reason == 'length':
            print("⚠️ Warning: Visual analysis response was truncated due to length limit")
            print("   Some visual bugs may not have been captured")
        elif choice.finish_reason == 'content_filter':
            print("❌ Visual Analysis Failed: Response blocked by content filter")
            return [], token_usage
        elif choice.finish_reason not in ['stop', 'length']:
            print(f"⚠️ Warning: Unexpected finish reason: {choice.finish_reason}")
        
        # Check for refusal (OpenAI only)
        if hasattr(choice.message, 'refusal') and choice.message.refusal:
            print(f"❌ Visual Analysis Failed: Model refused to respond")
            print(f"   Refusal reason: {choice.message.refusal}")
            return [], token_usage
        
        # Check if parsing was successful
        result = choice.message.parsed
        if result is None:
            print("❌ Visual Analysis Failed: Could not parse response into structured format")
            if hasattr(choice.message, 'content') and choice.message.content:
                print(f"   Raw response: {choice.message.content[:200]}...")
            return [], token_usage
        
        # Validate that result has the expected structure
        if not hasattr(result, 'visual_bugs'):
            print("❌ Visual Analysis Failed: Response missing 'visual_bugs' field")
            return [], token_usage
        
        # Process successful response
        if result.visual_bugs and len(result.visual_bugs) > 0:
            # Add screenshot paths and step numbers to visual bugs
            for bug in result.visual_bugs:
                if 1 <= bug.step_number <= len(screenshot_paths):
                    bug.screenshot_path = screenshot_paths[bug.step_number - 1]
                else:
                    # Default to first screenshot if step number is invalid
                    print(f"⚠️ Warning: Visual bug '{bug.name}' has invalid step number {bug.step_number}, defaulting to step 1")
                    if screenshot_paths and len(screenshot_paths) > 0:
                        bug.screenshot_path = screenshot_paths[0]
                        bug.step_number = 1
                    else:
                        bug.screenshot_path = ""
                        bug.step_number = 1
            
            print(f"✅ Visual Analysis Complete: Found {len(result.visual_bugs)} visual bugs")
            print(f"   Token usage: {token_usage['total_tokens']} total ({token_usage['prompt_tokens']} prompt + {token_usage['completion_tokens']} completion)")
            
            # Show a summary of visual bugs by severity
            severity_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
            for bug in result.visual_bugs:
                severity_counts[bug.severity] = severity_counts.get(bug.severity, 0) + 1
            print(f"   Breakdown: Critical={severity_counts[1]}, Major={severity_counts[2]}, "
                  f"Moderate={severity_counts[3]}, Minor={severity_counts[4]}, Cosmetic={severity_counts[5]}")
            
            return result.visual_bugs, token_usage
        else:
            print("✅ Visual Analysis Complete: No visual bugs detected")
            print(f"   Token usage: {token_usage['total_tokens']} total ({token_usage['prompt_tokens']} prompt + {token_usage['completion_tokens']} completion)")
            return [], token_usage
            
    except Exception as e:
        print(f"❌ Error during visual analysis: {type(e).__name__}")
        print(f"   Details: {str(e)}")
        # Print traceback for debugging
        print(f"   Traceback:\n{traceback.format_exc()}")
        return [], token_usage
    

