import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from dotenv import load_dotenv, find_dotenv
load_dotenv(find_dotenv(filename=".env", raise_error_if_not_found=True))
from openai import OpenAI
from agent.output_schema.test_execution_schema import AccessibilityIssue, ActionStep
from pydantic import BaseModel
import base64
import traceback
from pathlib import Path
import json

# Initialize clients - will be created when needed based on provider
_accessibility_client_openai = None
_accessibility_client_gemini = None
_accessibility_client_anthropic = None  # [CLAUDE]

def _get_openai_client():
    global _accessibility_client_openai
    if _accessibility_client_openai is None:
        _accessibility_client_openai = OpenAI()
    return _accessibility_client_openai

def _get_gemini_client():
    global _accessibility_client_gemini
    if _accessibility_client_gemini is None:
        try:
            from google import genai
            from google.genai import types
            _accessibility_client_gemini = genai.Client()
        except ImportError:
            raise ImportError("google-genai package not installed. Install it with: pip install google-genai")
    return _accessibility_client_gemini

def _get_anthropic_client():  # [CLAUDE]
    global _accessibility_client_anthropic
    if _accessibility_client_anthropic is None:
        import anthropic
        _accessibility_client_anthropic = anthropic.Anthropic()
    return _accessibility_client_anthropic

def load_html_from_file(html_file_path: str) -> str:
    """
    Load HTML content from a file path.
    
    Args:
        html_file_path: Path to the HTML file (can be relative or absolute)
        
    Returns:
        HTML content as string, or empty string if file cannot be read
    """
    if not html_file_path:
        return ""
    
    try:
        html_path = Path(html_file_path)
        if not html_path.exists():
            print(f"⚠️ Warning: HTML file not found: {html_file_path}")
            return ""
        
        with open(html_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
        return html_content
    except Exception as e:
        print(f"⚠️ Warning: Could not load HTML from file {html_file_path}: {str(e)}")
        return ""

class AccessibilityIssueAnalysis(BaseModel):
    """Container for accessibility issue analysis results"""
    accessibility_issues: list[AccessibilityIssue]

ACCESSIBILITY_ANALYSIS_PROMPT = """
You are a senior Accessibility QA engineer performing WCAG 2.1 Level AA compliance testing on web applications.

**CRITICAL: IGNORE OVERLAY ELEMENTS**
These screenshots contain colored rectangular overlays with numbers/IDs that are used for browser automation.
DO NOT flag these overlays as accessibility issues - they are testing tools, not part of the actual UI.
Examples of what to IGNORE:
- Colored boxes/rectangles with numbers (red, green, blue boxes)
- Element ID tags or labels overlaid on the page
- Any numbered markers or automation indicators

**YOUR TASK:**
Analyze both the HTML structure and visual appearance (from screenshots) to identify WCAG 2.1 Level AA compliance issues.
Focus on common critical accessibility problems that affect users with disabilities.

**PRIORITY ISSUES TO CHECK:**

1. **Missing Alt Text on Images** (WCAG 1.1.1 - Level A)
   - Images without alt attributes or empty alt attributes
   - Decorative images that should have alt=""

2. **Insufficient Color Contrast** (WCAG 1.4.3 - Level AA)
   - Text contrast ratio below 4.5:1 for normal text (below 18pt or 14pt bold)
   - Text contrast ratio below 3:1 for large text (18pt+ or 14pt+ bold)
   - UI components and graphical objects below 3:1

3. **Missing Form Labels or ARIA Labels** (WCAG 3.3.2 - Level A, 4.1.2 - Level A)
   - Input fields without associated <label> elements
   - Form controls without aria-label or aria-labelledby
   - Required fields not marked with aria-required

4. **Keyboard Navigation Issues** (WCAG 2.1.1 - Level A, 2.4.7 - Level AA)
   - Keyboard traps where users cannot navigate away
   - Missing visible focus indicators on interactive elements
   - Focus order that doesn't follow logical sequence

5. **Missing ARIA Roles/Attributes** (WCAG 4.1.2 - Level A)
   - Interactive elements without proper ARIA roles
   - Custom widgets missing aria attributes (aria-expanded, aria-selected, etc.)
   - Missing aria-live regions for dynamic content

6. **Missing Page Titles or Improper Heading Hierarchy** (WCAG 2.4.2 - Level A, 1.3.1 - Level A)
   - Missing or generic <title> tags
   - Heading levels that skip (e.g., h1 to h3)
   - Incorrect heading hierarchy

7. **Non-semantic HTML** (WCAG 1.3.1 - Level A)
   - Use of <div> or <span> where semantic elements should be used (nav, main, article, section, header, footer)
   - Clickable divs instead of buttons or links

8. **Missing Skip Links or Navigation Landmarks** (WCAG 2.4.1 - Level A)
   - No skip to main content link
   - Missing ARIA landmarks (role="navigation", role="main", etc.)

9. **Form Error Messages Not Associated** (WCAG 3.3.1 - Level A, 3.3.3 - Level AA)
   - Error messages not associated with form fields using aria-describedby
   - Error messages not announced to screen readers

10. **Missing Language Attribute** (WCAG 3.1.1 - Level A)
    - <html> tag missing lang attribute

11. **Missing Focus Visible Indicators** (WCAG 2.4.7 - Level AA)
    - Interactive elements without visible focus styles
    - Focus outline removed via CSS

12. **Empty Links or Buttons** (WCAG 4.1.2 - Level A)
    - Links or buttons with no accessible name
    - Icon-only buttons without aria-label

**SEVERITY CLASSIFICATION:**
Use this strict matrix for severity ratings:
- 1 (Critical): Prevents access for users with disabilities (keyboard traps, missing required labels, no alternative text on critical images)
- 2 (Major): Significantly impacts usability (poor contrast on main content, missing form labels, no skip links)
- 3 (Moderate): Affects usability but workarounds exist (missing ARIA roles, heading hierarchy issues)
- 4 (Minor): Small usability issues (decorative images without alt="", minor contrast issues)
- 5 (Cosmetic): Very minor issues with minimal impact

**OUTPUT REQUIREMENTS:**
- Provide a short, descriptive issue_name for each accessibility issue
- Include detailed description explaining what is wrong and how it affects users
- Specify the WCAG criterion ID (e.g., "1.1.1", "1.4.3", "2.1.1", "2.4.2")
- Specify the WCAG level ("A", "AA", or "AAA") - focus on "AA" for Level AA compliance
- Provide element_location (CSS selector, XPath, or descriptive location)
- Include specific, actionable recommendation on how to fix the issue
- Link to the correct step_number and screenshot_path from the ActionStep
- Report each unique issue only once per step
- If no accessibility issues found (excluding overlays), return empty list

Remember: Focus ONLY on the actual website UI and HTML structure, not the automation overlay elements!
Analyze both HTML code and visual appearance to identify accessibility barriers.
"""

def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")

def analyse_accessibility_issues(action_steps: list[ActionStep], provider: str = "openai") -> tuple[list[AccessibilityIssue], dict]:
    """
    Analyze action steps (HTML and screenshots) using vision model to detect WCAG 2.1 AA accessibility issues.
    
    Args:
        action_steps: List of ActionStep objects containing page_html (file path) and screenshot_path
        provider: LLM provider to use ("openai" or "gemini")
        
    Returns:
        Tuple of (list of AccessibilityIssue objects, token usage dict)
    """
    token_usage = {
        "total_tokens": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0
    }
    
    if not action_steps:
        print("No action steps to analyze for accessibility issues")
        return [], token_usage
    
    print(f"\n♿ Analyzing {len(action_steps)} action steps for accessibility issues (WCAG 2.1 AA)...")
    
    # Build content with prompt and all action steps (HTML + screenshots)
    content = [
        {
            "type": "text",
            "text": ACCESSIBILITY_ANALYSIS_PROMPT
        }
    ]
    
    # Add each action step with HTML and screenshot
    for action_step in action_steps:
        try:
            # Add step separator
            content.append({
                "type": "text",
                "text": f"\n--- Step {action_step.step_number} ---"
            })
            
            # Load HTML content from file (page_html now contains file path)
            html_content = load_html_from_file(action_step.page_html)
            
            if html_content:
                # Truncate if too large (keep truncation logic but note it's loaded from file)
                if len(html_content) > 50000:
                    html_content = html_content[:50000] + "\n... (HTML truncated for length)"
                    print(f"⚠️ Warning: Step {action_step.step_number} HTML truncated (>50k chars)")
                
                content.append({
                    "type": "text",
                    "text": f"<HTML>\n{html_content}\n</HTML>"
                })
            else:
                if action_step.page_html:
                    print(f"⚠️ Warning: Step {action_step.step_number} HTML file path provided but content could not be loaded: {action_step.page_html}")
                else:
                    print(f"⚠️ Warning: Step {action_step.step_number} has no HTML file path")
            
            # Add screenshot
            if action_step.screenshot_path:
                try:
                    base64_image = encode_image(action_step.screenshot_path)
                    content.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}",
                        },
                    })
                except Exception as e:
                    print(f"⚠️ Warning: Could not encode screenshot for step {action_step.step_number}: {str(e)}")
            else:
                print(f"⚠️ Warning: Step {action_step.step_number} has no screenshot path")
                
        except Exception as e:
            print(f"⚠️ Warning: Could not process step {action_step.step_number}: {str(e)}")
            continue

    # Send to vision model for analysis (OpenAI or Gemini)
    try:
        if provider.lower() == "gemini":
            # Use Gemini for analysis
            from google.genai import types
            
            gemini_client = _get_gemini_client()
            
            # Build Gemini content with prompt, HTML, and images
            gemini_contents = [ACCESSIBILITY_ANALYSIS_PROMPT]
            
            # Add each action step with HTML and screenshot
            for action_step in action_steps:
                try:
                    gemini_contents.append(f"\n--- Step {action_step.step_number} ---")
                    
                    # Load HTML content from file
                    html_content = load_html_from_file(action_step.page_html)
                    if html_content:
                        if len(html_content) > 50000:
                            html_content = html_content[:50000] + "\n... (HTML truncated for length)"
                        gemini_contents.append(f"<HTML>\n{html_content}\n</HTML>")
                    
                    # Add screenshot
                    if action_step.screenshot_path:
                        try:
                            with open(action_step.screenshot_path, 'rb') as f:
                                image_bytes = f.read()
                            
                            # Determine MIME type
                            mime_type = "image/png"
                            if action_step.screenshot_path.lower().endswith('.jpg') or action_step.screenshot_path.lower().endswith('.jpeg'):
                                mime_type = "image/jpeg"
                            elif action_step.screenshot_path.lower().endswith('.png'):
                                mime_type = "image/png"
                            
                            gemini_contents.append(
                                types.Part.from_bytes(
                                    data=image_bytes,
                                    mime_type=mime_type,
                                )
                            )
                        except Exception as e:
                            print(f"⚠️ Warning: Could not load screenshot for step {action_step.step_number}: {str(e)}")
                except Exception as e:
                    print(f"⚠️ Warning: Could not process step {action_step.step_number}: {str(e)}")
                    continue
            
            # Use Gemini's structured output with response_schema
            response_obj = gemini_client.models.generate_content(
                model='gemini-2.5-flash',
                contents=gemini_contents,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": AccessibilityIssueAnalysis,
                }
            )
            
            # Gemini returns the structured output directly
            # Parse the response text as JSON and validate with Pydantic
            response_text = response_obj.text if hasattr(response_obj, 'text') else str(response_obj)
            response_data = json.loads(response_text)
            result = AccessibilityIssueAnalysis(**response_data)
            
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
            import anthropic as _anthropic_module
            anthropic_client = _get_anthropic_client()

            # Convert OpenAI-style content to Anthropic format
            anthropic_content = []
            for item in content:
                if item.get("type") == "text":
                    anthropic_content.append({"type": "text", "text": item["text"]})
                elif item.get("type") == "image_url":
                    # Extract base64 data from data URL
                    data_url = item["image_url"]["url"]
                    if data_url.startswith("data:"):
                        header, b64data = data_url.split(",", 1)
                        mime_type = header.split(";")[0].split(":")[1]
                        anthropic_content.append({
                            "type": "image",
                            "source": {"type": "base64", "media_type": mime_type, "data": b64data}
                        })
            anthropic_content.append({"type": "text", "text": f"\nRespond ONLY with valid JSON matching this schema: {AccessibilityIssueAnalysis.model_json_schema()}"})

            claude_response = anthropic_client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                messages=[{"role": "user", "content": anthropic_content}]
            )

            token_usage["prompt_tokens"] = claude_response.usage.input_tokens
            token_usage["completion_tokens"] = claude_response.usage.output_tokens
            token_usage["total_tokens"] = claude_response.usage.input_tokens + claude_response.usage.output_tokens

            import json as _json
            response_text = claude_response.content[0].text
            response_data = _json.loads(response_text)
            result = AccessibilityIssueAnalysis(**response_data)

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
            accessibility_agent_client = _get_openai_client()
            response = accessibility_agent_client.beta.chat.completions.parse(
                model="gpt-5-mini",
                messages=[
                    {
                        "role": "user",
                        "content": content
                    }
                ],
                response_format=AccessibilityIssueAnalysis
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
            print("❌ Accessibility Analysis Failed: No response choices returned from API")
            return [], token_usage
        
        choice = response.choices[0]
        
        # Check finish reason
        if choice.finish_reason == 'length':
            print("⚠️ Warning: Accessibility analysis response was truncated due to length limit")
            print("   Some accessibility issues may not have been captured")
        elif choice.finish_reason == 'content_filter':
            print("❌ Accessibility Analysis Failed: Response blocked by content filter")
            return [], token_usage
        elif choice.finish_reason not in ['stop', 'length']:
            print(f"⚠️ Warning: Unexpected finish reason: {choice.finish_reason}")
        
        # Check for refusal (OpenAI only)
        if hasattr(choice.message, 'refusal') and choice.message.refusal:
            print(f"❌ Accessibility Analysis Failed: Model refused to respond")
            print(f"   Refusal reason: {choice.message.refusal}")
            return [], token_usage
        
        # Check if parsing was successful
        result = choice.message.parsed
        if result is None:
            print("❌ Accessibility Analysis Failed: Could not parse response into structured format")
            if hasattr(choice.message, 'content') and choice.message.content:
                print(f"   Raw response: {choice.message.content[:200]}...")
            return [], token_usage
        
        # Validate that result has the expected structure
        if not hasattr(result, 'accessibility_issues'):
            print("❌ Accessibility Analysis Failed: Response missing 'accessibility_issues' field")
            return [], token_usage
        
        # Process successful response
        if result.accessibility_issues and len(result.accessibility_issues) > 0:
            # Validate and link screenshot paths and step numbers from ActionStep objects
            for issue in result.accessibility_issues:
                # Validate step_number is within valid range
                if 1 <= issue.step_number <= len(action_steps):
                    # Link screenshot_path from corresponding ActionStep
                    corresponding_step = action_steps[issue.step_number - 1]
                    issue.screenshot_path = corresponding_step.screenshot_path
                else:
                    # Default to first action step if step number is invalid
                    print(f"⚠️ Warning: Accessibility issue '{issue.issue_name}' has invalid step number {issue.step_number}, defaulting to step 1")
                    if action_steps and len(action_steps) > 0:
                        issue.screenshot_path = action_steps[0].screenshot_path
                        issue.step_number = 1
                    else:
                        issue.screenshot_path = ""
                        issue.step_number = 1
            
            print(f"✅ Accessibility Analysis Complete: Found {len(result.accessibility_issues)} accessibility issues")
            print(f"   Token usage: {token_usage['total_tokens']} total ({token_usage['prompt_tokens']} prompt + {token_usage['completion_tokens']} completion)")
            
            # Show a summary of accessibility issues by severity
            severity_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
            for issue in result.accessibility_issues:
                severity_counts[issue.severity] = severity_counts.get(issue.severity, 0) + 1
            print(f"   Breakdown: Critical={severity_counts[1]}, Major={severity_counts[2]}, "
                  f"Moderate={severity_counts[3]}, Minor={severity_counts[4]}, Cosmetic={severity_counts[5]}")
            
            return result.accessibility_issues, token_usage
        else:
            print("✅ Accessibility Analysis Complete: No accessibility issues detected")
            print(f"   Token usage: {token_usage['total_tokens']} total ({token_usage['prompt_tokens']} prompt + {token_usage['completion_tokens']} completion)")
            return [], token_usage
            
    except Exception as e:
        print(f"❌ Error during accessibility analysis: {type(e).__name__}")
        print(f"   Details: {str(e)}")
        # Print traceback for debugging
        print(f"   Traceback:\n{traceback.format_exc()}")
        return [], token_usage

