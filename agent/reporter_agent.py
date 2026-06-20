import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from dotenv import load_dotenv, find_dotenv
load_dotenv(find_dotenv(filename=".env", raise_error_if_not_found=True))
from openai import OpenAI
from agent.output_schema.test_execution_schema import (
    TestCase, 
    TestCaseReport, 
    CompiledBug, 
    DeduplicatedBug,
    BugOccurrence,
    DeduplicatedAccessibilityIssue,
    AgentStep,
    ActionStep,
    Bug,
    VisualBug,
    AccessibilityIssue
)
from pydantic import BaseModel, Field
from typing import Optional
import json
import traceback
from datetime import datetime

# Initialize clients - will be created when needed based on provider
_reporter_client_openai = None
_reporter_client_gemini = None
_reporter_client_anthropic = None  # [CLAUDE]

def _get_openai_client():
    global _reporter_client_openai
    if _reporter_client_openai is None:
        _reporter_client_openai = OpenAI()
    return _reporter_client_openai

def _get_gemini_client():
    global _reporter_client_gemini
    if _reporter_client_gemini is None:
        try:
            from google import genai
            _reporter_client_gemini = genai.Client()
        except ImportError:
            raise ImportError("google-genai package not installed. Install it with: pip install google-genai")
    return _reporter_client_gemini

def _get_anthropic_client():  # [CLAUDE]
    global _reporter_client_anthropic
    if _reporter_client_anthropic is None:
        import anthropic
        _reporter_client_anthropic = anthropic.Anthropic()
    return _reporter_client_anthropic

REPORTER_PROMPT = """
You are a senior Test Execution Report Analyst. Your task is to compile test execution data into a comprehensive, structured report.

**YOUR TASK:**

1. **Generate Execution Summary**
   - Analyze all ActionSteps to create a narrative summary of the test execution
   - Describe the main flow of actions performed during testing
   - Focus on the sequence of actions and key milestones
   - Keep it concise but informative (2-4 paragraphs)

2. **Determine Goal Completion Status**
   - Analyze the execution summary, action steps, and final state
   - Determine if the test goal/objective was completed successfully
   - Set goal_completed to True if:
     * The test reached its intended end state
     * All required actions were performed
     * The test completed without critical failures that prevented goal achievement
   - Set goal_completed to False if:
     * The test was interrupted or stopped early
     * Critical bugs prevented goal completion
     * The intended end state was not reached
     * The test failed to complete its primary objective

3. **Compile and Deduplicate Bugs**
   - First, compile bugs with steps to reproduce (similar to before):
     * For each Bug in the test case:
       - Find the related AgentStep by matching `step_number_where_bug_occured` with AgentStep.step_number
       - Find all ActionSteps with step_number <= bug's step_number_where_bug_occured (these are the steps leading up to the bug)
       - Create a narrative "steps_to_reproduce" that combines:
         * High-level context from AgentStep (what was being attempted)
         * Granular actions from relevant ActionSteps (how it was done)
         * Format as: "Step 1: [High-level goal] ([specific actions performed]). Step 2: [Next goal] ([actions])... Step N: [Bug description]"
       - Store the related AgentStep (if found)
       - Store list of related ActionStep numbers (step_number values)
       - Preserve all original Bug fields (severity, bug_description, expected_outcome, actual_outcome)
   
   - Then, deduplicate compiled bugs by grouping similar bugs:
     * Group bugs by similar bug descriptions/categories
     * Examples of grouping:
       - All "button not responding" or "button not clickable" issues → "Button Not Responding"
       - All "form validation errors" or "form submission errors" → "Form Validation/Submission Error"
       - All "navigation link broken" or "link not working" → "Navigation Link Broken"
       - All "typo" or "text error" issues → "Text/Typo Errors"
       - All "alignment" or "layout" issues → "Layout/Alignment Issues"
     * For each group:
       - Create a category name (bug_category)
       - Write a generalized description of the bug type
       - Use the HIGHEST severity in the group
       - Create an occurrences list with all specific instances:
         * Include step_number_where_bug_occured, bug_description, expected_outcome, actual_outcome, steps_to_reproduce, related_action_steps from each compiled bug
       * Set total_occurrences to the count
     * Group by semantic similarity, not exact string matching
     * Also include VisualBugs in the deduplication process - treat them the same as regular bugs

4. **Deduplicate Accessibility Issues**
   - Group AccessibilityIssues by similar issue descriptions/categories
   - Examples of grouping:
     * All "missing alt text" or "missing alternative text" issues → "Missing Alt Text on Images"
     * All "insufficient contrast" or "color contrast" issues → "Insufficient Color Contrast"
     * All "missing form labels" issues → "Missing Form Labels"
   - For each group:
     * Create a category name (issue_category)
     * Write a generalized description of the issue type
     * Use the WCAG criterion and level from the issues (should be same within group)
     * Use the HIGHEST severity in the group
     * Create an occurrences list with all specific instances:
       - Include step_number, element_location, screenshot_path, recommendation from each original issue
     * Set total_occurrences to the count
   - Group by semantic similarity, not exact string matching

**OUTPUT REQUIREMENTS:**
- Be thorough and accurate in compiling the information
- For steps_to_reproduce, create clear, actionable narratives
- For bug deduplication, group logically but preserve all specific occurrence details (step numbers, descriptions, etc.)
- For accessibility deduplication, group logically but preserve all specific location details
- If no bugs/visual bugs/accessibility issues exist, return empty lists (not None)
- Include both compiled_bugs (for backward compatibility) and deduplicated_bugs (for the new deduplicated format)

**EXAMPLE STEPS TO REPRODUCE FORMAT:**
"Step 1: Navigate to product page (clicked navigation menu item, scrolled to category section, clicked product card). 
Step 2: Add item to cart (clicked 'Add to Cart' button, confirmed selection in popup dialog). 
Step 3: View cart page (clicked cart icon in header, navigated to cart page). 
Step 4: [BUG OCCURS] Attempted to proceed to checkout but the 'Proceed to Checkout' button was non-functional and did not respond to clicks."
"""

class CompiledBugResponse(BaseModel):
    """CompiledBug response from LLM (without AgentStep reference - will be added in post-processing)"""
    severity: int
    bug_description: str
    step_number_where_bug_occured: int
    expected_outcome: str
    actual_outcome: str
    steps_to_reproduce: str
    related_action_steps: list[int] = Field(default_factory=list)

class DeduplicatedBugResponse(BaseModel):
    """Deduplicated bug response from LLM"""
    bug_category: str = Field(..., description="Grouped category name")
    description: str = Field(..., description="Generalized description of the bug type")
    severity: int = Field(..., description="Highest severity in the group")
    occurrences: list[BugOccurrence] = Field(..., description="All specific occurrences of this bug type")
    total_occurrences: int = Field(..., description="Total number of occurrences")

class TestCaseReportAnalysis(BaseModel):
    """Container for test case report compilation results"""
    execution_summary: str
    goal_completed: bool = Field(..., description="Whether the test goal/objective was completed successfully. True if the test completed its intended objective, False if it was interrupted, failed, or did not reach the intended end state.")
    compiled_bugs: list[CompiledBugResponse] = Field(default_factory=list, description="Compiled bugs with steps to reproduce (for backward compatibility)")
    deduplicated_bugs: list[DeduplicatedBugResponse] = Field(default_factory=list, description="Bugs grouped and deduplicated by category")
    deduplicated_accessibility_issues: list[DeduplicatedAccessibilityIssue]

def compile_test_case_report(test_case: TestCase, provider: str = "openai") -> tuple[Optional[TestCaseReport], dict]:
    """
    Compile test case execution data into a structured report.
    
    Args:
        test_case: TestCase object containing all execution data
        provider: LLM provider to use ("openai" or "gemini")
        
    Returns:
        Tuple of (TestCaseReport object with compiled information, token usage dict)
    """
    token_usage = {
        "total_tokens": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0
    }
    
    if not test_case:
        print("⚠️ Warning: Empty test case provided for report compilation")
        return None, token_usage
    
    print(f"\n📋 Compiling test case report...")
    print(f"   - {len(test_case.action_steps)} action steps")
    print(f"   - {len(test_case.bugs)} bugs")
    print(f"   - {len(test_case.visual_bugs)} visual bugs")
    print(f"   - {len(test_case.accessibility_issues)} accessibility issues")
    
    # Build content with prompt and test case data
    content = [
        {
            "type": "text",
            "text": REPORTER_PROMPT
        },
        {
            "type": "text",
            "text": "\n=== TEST CASE DATA ===\n"
        }
    ]
    
    # Add ActionSteps
    content.append({
        "type": "text",
        "text": f"\n--- ACTION STEPS ({len(test_case.action_steps)}) ---\n"
    })
    for action_step in test_case.action_steps:
        action_display = ", ".join(action_step.action) if action_step.action else "unknown"
        action_step_data = {
            "step_number": action_step.step_number,
            "actions": action_display,
            "model_evaluation": action_step.model_evaluation[:200] + "..." if len(action_step.model_evaluation) > 200 else action_step.model_evaluation,
            "next_goal": action_step.next_goal,
            "timestamp": action_step.timestamp
        }
        content.append({
            "type": "text",
            "text": json.dumps(action_step_data, indent=2)
        })
    
    # Add AgentSteps
    content.append({
        "type": "text",
        "text": f"\n--- AGENT STEPS ({len(test_case.steps)}) ---\n"
    })
    for agent_step in test_case.steps:
        agent_step_data = {
            "step_number": agent_step.step_number,
            "action_taken": agent_step.action_taken,
            "action_result": agent_step.action_result,
            "memory": agent_step.memory,
            "next_goal": agent_step.next_goal
        }
        content.append({
            "type": "text",
            "text": json.dumps(agent_step_data, indent=2)
        })
    
    # Add Bugs (regular bugs from bug reporting tool)
    content.append({
        "type": "text",
        "text": f"\n--- REGULAR BUGS ({len(test_case.bugs)}) ---\n(These need to be compiled with steps to reproduce and then deduplicated)\n"
    })
    for bug in test_case.bugs:
        bug_data = {
            "severity": bug.severity,
            "bug_description": bug.bug_description,
            "step_number_where_bug_occured": bug.step_number_where_bug_occured,
            "expected_outcome": bug.expected_outcome,
            "actual_outcome": bug.actual_outcome
        }
        content.append({
            "type": "text",
            "text": json.dumps(bug_data, indent=2)
        })
    
    # Add Visual Bugs (these should also be compiled with steps to reproduce and deduplicated along with regular bugs)
    content.append({
        "type": "text",
        "text": f"\n--- VISUAL BUGS ({len(test_case.visual_bugs)}) ---\n(These should be treated as bugs - compile with steps to reproduce and deduplicate with regular bugs)\n"
    })
    for vbug in test_case.visual_bugs:
        vbug_data = {
            "name": vbug.name,
            "description": vbug.description,
            "severity": vbug.severity,
            "step_number": vbug.step_number,
            "expected_outcome": vbug.expected_outcome,
            "actual_outcome": vbug.actual_outcome,
            "screenshot_path": vbug.screenshot_path
        }
        content.append({
            "type": "text",
            "text": json.dumps(vbug_data, indent=2)
        })
    
    # Add Accessibility Issues
    content.append({
        "type": "text",
        "text": f"\n--- ACCESSIBILITY ISSUES ({len(test_case.accessibility_issues)}) ---\n(These need to be grouped and deduplicated)\n"
    })
    for issue in test_case.accessibility_issues:
        issue_data = {
            "issue_name": issue.issue_name,
            "description": issue.description,
            "severity": issue.severity,
            "wcag_criterion": issue.wcag_criterion,
            "wcag_level": issue.wcag_level,
            "element_location": issue.element_location,
            "step_number": issue.step_number,
            "recommendation": issue.recommendation,
            "screenshot_path": issue.screenshot_path
        }
        content.append({
            "type": "text",
            "text": json.dumps(issue_data, indent=2)
        })
    
    # Send to LLM for analysis (OpenAI or Gemini)
    try:
        if provider.lower() == "gemini":
            # Use Gemini for analysis
            gemini_client = _get_gemini_client()
            
            # Build text content for Gemini (convert OpenAI format to plain text)
            text_content = REPORTER_PROMPT + "\n\n=== TEST CASE DATA ===\n"
            
            # Convert content array to text
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_content += item["text"]
            
            # Use Gemini's structured output with response_schema
            response_obj = gemini_client.models.generate_content(
                model='gemini-2.5-flash',
                contents=[text_content],
                config={
                    "response_mime_type": "application/json",
                    "response_schema": TestCaseReportAnalysis,
                }
            )
            
            # Gemini returns the structured output directly
            # Parse the response text as JSON and validate with Pydantic
            response_text = response_obj.text if hasattr(response_obj, 'text') else str(response_obj)
            response_data = json.loads(response_text)
            result = TestCaseReportAnalysis(**response_data)
            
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

            # Build text content for Claude (reporter is text-only)
            text_content = REPORTER_PROMPT + "\n\n=== TEST CASE DATA ===\n"
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_content += item["text"]
            text_content += f"\n\nRespond ONLY with valid JSON matching this schema: {TestCaseReportAnalysis.model_json_schema()}"

            claude_response = anthropic_client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=8192,
                messages=[{"role": "user", "content": text_content}]
            )

            token_usage["prompt_tokens"] = claude_response.usage.input_tokens
            token_usage["completion_tokens"] = claude_response.usage.output_tokens
            token_usage["total_tokens"] = claude_response.usage.input_tokens + claude_response.usage.output_tokens

            response_text = claude_response.content[0].text
            # Strip markdown code blocks if Claude wrapped response in ```json ... ```
            if response_text.strip().startswith("```"):
                response_text = response_text.strip().split("```")[1]
                if response_text.startswith("json"):
                    response_text = response_text[4:]
            response_data = json.loads(response_text)
            result = TestCaseReportAnalysis(**response_data)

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
            reporter_agent_client = _get_openai_client()
            response = reporter_agent_client.beta.chat.completions.parse(
                model="gpt-5-mini",
                messages=[
                    {
                        "role": "user",
                        "content": content
                    }
                ],
                response_format=TestCaseReportAnalysis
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
            print("❌ Report Compilation Failed: No response choices returned from API")
            return None, token_usage
        
        choice = response.choices[0]
        
        # Check finish reason
        if choice.finish_reason == 'length':
            print("⚠️ Warning: Report compilation response was truncated due to length limit")
        elif choice.finish_reason == 'content_filter':
            print("❌ Report Compilation Failed: Response blocked by content filter")
            return None, token_usage
        elif choice.finish_reason not in ['stop', 'length']:
            print(f"⚠️ Warning: Unexpected finish reason: {choice.finish_reason}")
        
        # Check for refusal (OpenAI only)
        if hasattr(choice.message, 'refusal') and choice.message.refusal:
            print(f"❌ Report Compilation Failed: Model refused to respond")
            print(f"   Refusal reason: {choice.message.refusal}")
            return None, token_usage
        
        # Check if parsing was successful
        result = choice.message.parsed
        if result is None:
            print("❌ Report Compilation Failed: Could not parse response into structured format")
            if hasattr(choice.message, 'content') and choice.message.content:
                print(f"   Raw response: {choice.message.content[:200]}...")
            return None, token_usage
        
        # Validate that result has the expected structure
        if not hasattr(result, 'execution_summary') or not hasattr(result, 'goal_completed') or not hasattr(result, 'deduplicated_bugs') or not hasattr(result, 'deduplicated_accessibility_issues'):
            print("❌ Report Compilation Failed: Response missing required fields")
            return None, token_usage
        
        # Now we need to post-process to link AgentSteps to CompiledBugs (for backward compatibility)
        # and create deduplicated bugs
        compiled_bugs_with_refs = []
        if hasattr(result, 'compiled_bugs') and result.compiled_bugs:
            for compiled_bug_response in result.compiled_bugs:
                # Find related AgentStep
                related_agent_step = None
                for agent_step in test_case.steps:
                    if agent_step.step_number == compiled_bug_response.step_number_where_bug_occured:
                        related_agent_step = agent_step
                        break
                
                # Create CompiledBug with AgentStep reference
                compiled_bug_with_ref = CompiledBug(
                    severity=compiled_bug_response.severity,
                    bug_description=compiled_bug_response.bug_description,
                    step_number_where_bug_occured=compiled_bug_response.step_number_where_bug_occured,
                    expected_outcome=compiled_bug_response.expected_outcome,
                    actual_outcome=compiled_bug_response.actual_outcome,
                    steps_to_reproduce=compiled_bug_response.steps_to_reproduce,
                    related_agent_step=related_agent_step,
                    related_action_steps=compiled_bug_response.related_action_steps
                )
                compiled_bugs_with_refs.append(compiled_bug_with_ref)
        
        # Convert deduplicated bug responses to DeduplicatedBug objects
        deduplicated_bugs = []
        if hasattr(result, 'deduplicated_bugs') and result.deduplicated_bugs:
            for deduplicated_bug_response in result.deduplicated_bugs:
                deduplicated_bug = DeduplicatedBug(
                    bug_category=deduplicated_bug_response.bug_category,
                    description=deduplicated_bug_response.description,
                    severity=deduplicated_bug_response.severity,
                    occurrences=deduplicated_bug_response.occurrences,
                    total_occurrences=deduplicated_bug_response.total_occurrences
                )
                deduplicated_bugs.append(deduplicated_bug)
        
        # Create TestCaseReport with all components
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        test_case_report = TestCaseReport(
            test_case_name=test_case.test_case_name if hasattr(test_case, 'test_case_name') and test_case.test_case_name else "",
            execution_summary=result.execution_summary,
            goal_completed=result.goal_completed,
            total_action_steps=len(test_case.action_steps),
            compiled_bugs=compiled_bugs_with_refs,  # Keep for backward compatibility
            deduplicated_bugs=deduplicated_bugs,  # New deduplicated format
            visual_bugs=test_case.visual_bugs,  # Pass through as-is
            deduplicated_accessibility_issues=result.deduplicated_accessibility_issues,
            timestamp=timestamp,
            metadata={
                "total_agent_steps": len(test_case.steps),
                "original_bug_count": len(test_case.bugs),
                "original_visual_bug_count": len(test_case.visual_bugs),
                "original_accessibility_issue_count": len(test_case.accessibility_issues)
            }
        )
        
        print(f"✅ Report compilation complete")
        print(f"   - Execution summary generated")
        print(f"   - Goal completed: {'✅ Yes' if result.goal_completed else '❌ No'}")
        print(f"   - {len(compiled_bugs_with_refs)} bugs compiled with steps to reproduce")
        print(f"   - {len(deduplicated_bugs)} bug groups (deduplicated)")
        print(f"   - {len(result.deduplicated_accessibility_issues)} accessibility issue groups")
        print(f"   Token usage: {token_usage['total_tokens']} total ({token_usage['prompt_tokens']} prompt + {token_usage['completion_tokens']} completion)")
        
        return test_case_report, token_usage
        
    except Exception as e:
        print(f"❌ Error during report compilation: {type(e).__name__}")
        print(f"   Details: {str(e)}")
        print(f"   Traceback:\n{traceback.format_exc()}")
        return None, token_usage

