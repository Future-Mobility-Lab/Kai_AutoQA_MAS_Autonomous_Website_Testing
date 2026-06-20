import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from browser_use import Agent, ChatOpenAI, controller, Browser, ActionModel, ChatGoogle, ChatAnthropic  # [CLAUDE] added ChatAnthropic
from browser_use.browser.events import ScreenshotEvent
from browser_use.agent.service import Tools
from browser_use.agent.views import AgentHistoryList
from agent.output_schema.test_execution_schema import AgentStep, TestCase, Bug, VisualBug, ActionStep
from models.task_model import Task
from agent.vision_agent import analyse_screenshots_for_visual_bugs
from agent.accessibility_agent import analyse_accessibility_issues
from agent.reporter_agent import compile_test_case_report
from agent.tools.bug_report_tool import BugReporter
from agent.console_reporter import print_test_results, print_bug_summary, print_screenshots_summary


from dotenv import load_dotenv, find_dotenv
load_dotenv(find_dotenv(filename=".env", raise_error_if_not_found=True))
import asyncio
import json
from datetime import datetime
from pathlib import Path
import base64
import traceback
import uuid
import time

webllm = ChatOpenAI(model='gpt-5-mini')
googlellm = ChatGoogle(model='gemini-2.5-flash')
claudellm = ChatAnthropic(model='claude-sonnet-4-6')  # [CLAUDE] Claude Sonnet via browser-use built-in wrapper

# Browser will be initialized in main() after run_output_dir is created
browser = None

# Initialize bug reporter
bug_reporter = BugReporter()

tools = Tools()
@tools.action(description="Report a bug found during testing")
async def report_bug_tool(
    step_number: int,
    bug_description: str,
    severity: int,
    expected_outcome: str,
    actual_outcome: str
):
    """
    Report a bug found during testing.
    
    Args:
        step_number: The step number where the bug occurred
        bug_description: A concise description of the bug (e.g., 'Add to Cart button is misaligned')
        severity: Bug severity level (1=Critical, 2=Major, 3=Moderate, 4=Minor, 5=Cosmetic)
        expected_outcome: What should have happened
        actual_outcome: What actually happened
    
    Returns:
        A confirmation message that the bug was reported
    """
    # Report the bug
    bug = bug_reporter.report_bug(
        step_number=step_number,
        description=bug_description,
        severity=severity,
        expected=expected_outcome,
        actual=actual_outcome,
        screenshot_path=None
    )
    
    print(f"🐛 Bug #{len(bug_reporter.get_all_bugs())} reported - Severity {severity}: {bug_description}")
    
    return f"Bug reported successfully: Severity {severity} - {bug_description}"

def base64_to_image(base64_string: str, output_filename: str):
    """Convert base64 string to image."""
    import base64
    import os

    if not os.path.exists(os.path.dirname(output_filename)):
        os.makedirs(os.path.dirname(output_filename))

    img_data = base64.b64decode(base64_string)
    with open(output_filename, "wb") as f:
        f.write(img_data)
    return output_filename

# Global lists to track actions and screenshots (defined at module level)
manual_screenshots = []
action_steps_list = []
action_step_counter = 0
run_output_dir = None  # Will be set in main() to the timestamped folder
task_obj = None  # Will be set in main() to store the original task object

async def record_action_step_callback(agent: Agent) -> None:
    """
    Callback function to record granular actions at the end of each step.
    Uses agent.AgentOutput to access action details.
    Reference: https://github.com/browser-use/browser-use/blob/main/browser_use/agent/views.py
    
    Captures:
    - Action taken by the agent
    - Thinking/reasoning
    - Memory
    - Evaluation
    - Screenshot of the state after the action
    """
    global action_step_counter, run_output_dir
    
    try:
        
        action_step_counter += 1
        
        # Use the run output directory (created in main())
        if run_output_dir is None:
            print("⚠️ Warning: run_output_dir not set, using default folders")
            screenshots_dir = Path("screenshots")
            html_snapshots_dir = Path("html_snapshots")
        else:
            screenshots_dir = run_output_dir / "screenshots"
            html_snapshots_dir = run_output_dir / "html_snapshots"
        
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        html_snapshots_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate filename with timestamp and unique GUID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        unique_id = str(uuid.uuid4())
        
        # Get Page HTML and save to file
        page_html_filename = None
        try:
            cdp_session = await agent.browser_session.get_or_create_cdp_session()
            doc = await cdp_session.cdp_client.send.DOM.getDocument(session_id=cdp_session.session_id)
            html_result = await cdp_session.cdp_client.send.DOM.getOuterHTML(
                params={'nodeId': doc['root']['nodeId']}, session_id=cdp_session.session_id)
            page_html_content = html_result.get('outerHTML', '')
            
            if page_html_content:
                # Save HTML to file with unique name
                html_filename = f"html_{timestamp}_{unique_id}.html"
                html_file_path = html_snapshots_dir / html_filename
                with open(html_file_path, 'w', encoding='utf-8') as f:
                    f.write(page_html_content)
                page_html_filename = str(html_file_path)
                print(f"💾 HTML saved: {page_html_filename}")
            else:
                print(f"⚠️ Warning: Extracted HTML content is empty")
                page_html_filename = ""
        except Exception as e:
            print(f"⚠️ Warning: Could not extract or save page HTML: {str(e)}")
            page_html_filename = ""
        
        # Generate screenshot filename
        screenshot_filename = f"manual_{timestamp}.png"
        screenshot_path = screenshots_dir / screenshot_filename
        
        # Dispatch screenshot event
        screenshot_event = agent.browser_session.event_bus.dispatch(ScreenshotEvent(full_page=False))
        await screenshot_event
        result = await screenshot_event.event_result(raise_if_any=True, raise_if_none=True)
        
        saved_path = None
        if result:
            saved_path = base64_to_image(result, str(screenshot_path))
            manual_screenshots.append(saved_path)
            print(f"📸 Screenshot captured: {saved_path}")
        else:
            print(f"⚠️ Warning: No screenshot data received")
        
        # Access agent output to get action information
        model_outputs = agent.history.model_outputs()
        if model_outputs and len(model_outputs) > 0:
            output = model_outputs[-1]
            
            # Extract information from AgentOutput using correct property names
            if not hasattr(output, 'evaluation_previous_goal'):
                print(f"⚠️ Warning: AgentOutput missing 'evaluation_previous_goal' attribute")
            evaluation_previous_goal = output.evaluation_previous_goal
            
            if not hasattr(output, 'memory'):
                print(f"⚠️ Warning: AgentOutput missing 'memory' attribute")
            memory = output.memory 
            
            if not hasattr(output, 'next_goal'):
                print(f"⚠️ Warning: AgentOutput missing 'next_goal' attribute")
            next_goal = output.next_goal
            
            # Extract action names from list[ActionModel]
            action_names = []
            try:
                if isinstance(output.action, list):
                    if len(output.action) > 0:
                        for action_model in output.action:
                            try:
                                # Extract action name using model_dump()
                                action_data = action_model.model_dump(exclude_unset=True)
                                if action_data:
                                    action_name = next(iter(action_data.keys()))
                                    action_names.append(action_name)
                            except Exception as e:
                                # Skip this action if parsing fails
                                print(f"⚠️ Warning: Failed to parse action from ActionModel: {e}")
                                continue
                    else:
                        print(f"⚠️ Warning: output.action is an empty list")
                else:
                    print(f"❌ Error: output.action is not a list, got type: {type(output.action)}")
            except Exception as e:
                print(f"❌ Error: Failed to process output.action: {e}")
            
            # Use evaluation_previous_goal for model_evaluation field
            model_evaluation = evaluation_previous_goal if evaluation_previous_goal else ""
            
            # Create ActionStep object
            action_step = ActionStep(
                step_number=action_step_counter,
                action=action_names,  # Now list[str]
                model_evaluation=model_evaluation,
                next_goal=next_goal,
                screenshot_path=saved_path or "",
                timestamp=timestamp,
                page_html=page_html_filename or ""
            )
            
            action_steps_list.append(action_step)
            action_display = ", ".join(action_names) if action_names else "unknown"
            print(f"📝 Action Step {action_step_counter} recorded: {action_display}")
        else:
            print(f"⚠️ Warning: Could not access agent model outputs (empty history)")
        
    except Exception as e:
        error_msg = f"Failed to record action step: {str(e)}"
        print(f"❌ {error_msg}")
        print(f"   Traceback: {traceback.format_exc()}")

async def run_test_case(task: Task, test_case_name: str = "", provider: str = "openai"):
    """
    Run a test case using the web agent.
    
    Args:
        task: Task object from simple_test_case.py containing the test case steps
        test_case_name: Name/identifier for this test case (optional, defaults to empty string)
        provider: LLM provider to use ("openai" or "gemini")
    """
    await _run_agent(task=task, task_obj=task, test_case_name=test_case_name, provider=provider)

async def run_test_case_from_prompt(prompt: str, test_case_name: str = "", provider: str = "openai"):
    """
    Run a test case using a string prompt instead of a Task object.
    
    Args:
        prompt: String prompt describing the test case to execute
        test_case_name: Name/identifier for this test case (optional, defaults to empty string)
        provider: LLM provider to use ("openai" or "gemini")
    """
    await _run_agent(task_prompt_override=prompt, task_obj=None, test_case_name=test_case_name, provider=provider)

async def _run_agent(task: Task = None, task_obj: Task = None, task_prompt_override: str = None, test_case_name: str = "", provider: str = "openai"):
    """
    Internal method to run the web agent with either a Task object or a string prompt.
    
    Args:
        task: Task object from simple_test_case.py (optional if task_prompt_override is provided)
        task_obj: Task object to save for original_task_steps (optional)
        task_prompt_override: String prompt to use instead of task (optional)
    """
    global run_output_dir, browser, action_step_counter, action_steps_list, manual_screenshots
    # Store the original prompt string globally for saving
    globals()['original_prompt_string'] = task_prompt_override if task_prompt_override else None
    
    # Reset all tracking state for this test case execution
    action_step_counter = 0
    action_steps_list = []
    manual_screenshots = []
    bug_reporter.clear_bugs()
    
    # Create timestamped output folder for this test run
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_dir = Path("results")
    results_dir.mkdir(exist_ok=True)
    # Use test_case_name_timestamp format for folder name
    if test_case_name:
        folder_name = f"{test_case_name}_{timestamp}"
    else:
        folder_name = timestamp
    run_output_dir = results_dir / folder_name
    run_output_dir.mkdir(exist_ok=True)
    
    print(f"\n📁 Test run output folder: {run_output_dir}")
    
    # Initialize Browser with video recording to test case folder
    # Video will be saved as session.mp4 in the test case folder
    browser = Browser(
        headless=False,
        minimum_wait_page_load_time=3,  # in seconds
        record_video_dir=Path(run_output_dir)
    )
    
    initial_actions = [
        {'navigate': {'url': 'https://academybugs.com/find-bugs/', 'new_tab': True}},
    ]
    
    # Base prompt used for both Task objects and string prompts
    base_prompt = """You are an experienced Quality Assurance engineer who is conducting testing on a training website 
        to catch defects such as typos, misaligned images, formatting, and others. 
        
        IMPORTANT TOOLS AVAILABLE:
        1. 'report_bug_tool' - Call this whenever you encounter a bug during testing with the bug details.
        
        Be vigilant for the most common website bugs, including but not limited to:
- Margin errors (elements with unnecessary whitespace, not enough spacing, or incorrectly aligned margins)
- Display issues (content cut-off, hidden or overlapping elements, responsiveness problems on different devices, or unreadable text due to contrast or sizing)
- Misaligned images or components
- Broken navigation links, incorrect redirects
- Incorrect formatting (font, color, or element styling inconsistencies)
- Typos, missing or incorrect labels or tooltip text
- Missing or malfunctioning features or interactive elements
- Other visual or functional bugs typical on web interfaces

Additionally, DO NOT report standard cookie consent banners, permission requests, or privacy pop-ups as bugs. These elements should always be ignored, regardless of their appearance, unless specifically instructed to inspect them in the future. They are standard parts of web applications and not considered defects for the purposes of this inspection.
        
        AFTER EACH STEP, store the results of that step in the provided TestStep output schema with:
        - action_taken: What action was performed in this step
        - action_result: The outcome/result of the action
        - memory: Important information to remember
        - next_goal: What should be done next
        
        When you find a bug:
        1. Call report_bug_tool immediately with these parameters:
           - step_number: the current step number
           - bug_description: concise description of the issue
           - severity: 1-5 rating (see matrix below)
           - expected_outcome: what should have happened
           - actual_outcome: what actually happened
        2. Also document it in the TestStep output schema
        
        Rank the severity of bugs according to this matrix:
            - 1 - Critical: Prevents basic use of the website or causes data loss. Testing or production cannot continue. 
                    EG: Crashes, unreachable pages, data corruption
            - 2 - Major: Core features are broken or unavailable, but the website remains partially usable. Business impact is high.
                    EG: Forms fail to submit correctly, navigation links to key pages don't work, checkout errors, missing main images, or broken API responses.
            - 3 - Moderate: Non-critical functionality is affected, or a feature behaves incorrectly without stopping core operations.
                    EG: Wrong error messages, filters or sorting not working, minor performance lags, alignment issues on certain browsers, or optional features failing.
            - 4 - Minor: Small usability or text issues that do not affect the website's main functionality.
                    EG: Typos, misaligned elements, missing tooltips, incorrect link behavior, or inconsistent UI spacing. 
            - 5 - Cosmetic: Purely visual imperfections with no impact on usability or function.
                    EG: Slight color mismatches, low-resolution icons, small font inconsistencies, or minor animation glitches.
        
        IMPORTANT EXECUTION INSTRUCTIONS:
        - Perform the actions shown below, following the provided step number and actions in sequence.
        - Execute each step ONCE only. Do NOT repeat steps that have already been completed.
        - When you have completed ALL steps in the task list, IMMEDIATELY stop execution and generate the TestCase output.
        - DO NOT continue performing actions after all steps are complete. Once all steps are done, finalize the TestCase output and stop.
        - The TestCase output should reflect the complete execution of all steps, with each step executed exactly once.
        
        .\n"""
    
    # Build the full task prompt
    if task_prompt_override:
        # Use the base prompt with the provided string prompt
        full_task_prompt = base_prompt + task_prompt_override
    else:
        # Use the base prompt with the Task object
        full_task_prompt = base_prompt + str(task)
    
    # Store the task object globally for saving original task steps
    if task_obj:
        globals()['task_obj'] = task_obj
    else:
        globals()['task_obj'] = None
    
    # Select LLM based on provider
    if provider.lower() == "gemini":
        selected_llm = googlellm
        print(f"\n🤖 Using Google Gemini for web agent")
        print(f"⚠️  Note: Gemini may have compatibility issues with browser-use's structured output schema.")
        print(f"   The agent will retry failed attempts automatically.")
        # Increase max_failures for Gemini to give it more chances with structured output
        agent_settings = {"max_failures": 5}
    elif provider.lower() == "claude":  # [CLAUDE] Claude provider branch
        selected_llm = claudellm
        print(f"\n🤖 Using Claude (Anthropic) for web agent")
        agent_settings = {"max_failures": 5}
    else:
        selected_llm = webllm
        print(f"\n🤖 Using OpenAI for web agent")
        agent_settings = {}
    
    agent = Agent(
            task= full_task_prompt,
            llm=selected_llm,
            initial_actions=initial_actions,
            use_vision=True,
            browser=browser,
            output_model_schema=TestCase,
            tools=tools,
            **agent_settings
        )
    
    # Record start time for execution metrics
    execution_start_time = time.time()
    
    history = await agent.run(on_step_end=record_action_step_callback, max_steps=10)
    
    # Record end time and calculate execution duration
    execution_end_time = time.time()
    total_execution_time_seconds = execution_end_time - execution_start_time
    total_execution_time_minutes = total_execution_time_seconds / 60.0
    
    # Initialize token usage tracking for OpenAI-based agents only
    # Note: web agent uses browser-use framework which doesn't expose OpenAI token usage directly
    agent_token_usage = {}
    
    result = history.final_result()
    
    
    # Get bugs reported via the bug reporting tool
    tool_reported_bugs = bug_reporter.get_all_bugs()
    
    # Use manual screenshots captured by callback for visual analysis
    all_screenshots = manual_screenshots
    
    if result:
        parsed_dict = json.loads(result)
        # Add test_case_name to the parsed data if not present
        if 'test_case_name' not in parsed_dict:
            parsed_dict['test_case_name'] = test_case_name
        parsed: TestCase = TestCase.model_validate(parsed_dict)
        # Ensure test_case_name is set (override if needed)
        if test_case_name:
            parsed.test_case_name = test_case_name
        
        # Merge bugs from bug reporting tool into the test case
        # Convert BugReport objects to Bug objects and append to test case
        for bug_report in tool_reported_bugs:
            bug = Bug(
                severity=bug_report.severity,
                bug_description=bug_report.bug_description,
                step_number_where_bug_occured=bug_report.step_number_where_bug_occured,
                expected_outcome=bug_report.expected_outcome,
                actual_outcome=bug_report.actual_outcome
            )
            # Check if bug is not already in the list (avoid duplicates)
            is_duplicate = any(
                b.bug_description == bug.bug_description and 
                b.step_number_where_bug_occured == bug.step_number_where_bug_occured
                for b in parsed.bugs
            )
            if not is_duplicate:
                parsed.bugs.append(bug)
        
        # Perform visual bug analysis using vision agent
        print("\n" + "="*50)
        print("VISUAL BUG ANALYSIS")
        print("="*50)
        print(f"Using {len(all_screenshots)} manual screenshots for AI vision analysis...")
        print(f"Provider: {provider}")
        visual_bugs, vision_token_usage = analyse_screenshots_for_visual_bugs(all_screenshots, provider=provider)
        agent_token_usage["vision_agent"] = vision_token_usage
        
        # Add visual bugs to test case
        if not hasattr(parsed, 'visual_bugs'):
            print(f"⚠️ Warning: TestCase missing 'visual_bugs' attribute")
        if visual_bugs:
            parsed.visual_bugs = visual_bugs
            print(f"Found {len(visual_bugs)} visual bugs via vision analysis")
        else:
            parsed.visual_bugs = []
            print("No visual bugs detected")
        
        # Add action steps to test case
        if not hasattr(parsed, 'action_steps'):
            print(f"⚠️ Warning: TestCase missing 'action_steps' attribute")
        parsed.action_steps = action_steps_list
        print(f"\n📊 Recorded {len(action_steps_list)} granular action steps")
        
        # Perform accessibility analysis using accessibility agent
        print("\n" + "="*50)
        print("ACCESSIBILITY ANALYSIS")
        print("="*50)
        print(f"Analyzing {len(action_steps_list)} action steps for WCAG 2.1 AA compliance...")
        print(f"Provider: {provider}")
        accessibility_issues, accessibility_token_usage = analyse_accessibility_issues(action_steps_list, provider=provider)
        agent_token_usage["accessibility_agent"] = accessibility_token_usage
        
        # Add accessibility issues to test case
        if not hasattr(parsed, 'accessibility_issues'):
            print(f"⚠️ Warning: TestCase missing 'accessibility_issues' attribute")
        if accessibility_issues:
            parsed.accessibility_issues = accessibility_issues
            print(f"Found {len(accessibility_issues)} accessibility issues")
        else:
            parsed.accessibility_issues = []
            print("No accessibility issues detected")
        
        # Generate compiled test case report
        print("\n" + "="*50)
        print("TEST CASE REPORT GENERATION")
        print("="*50)
        print(f"Provider: {provider}")
        test_case_report, reporter_token_usage = compile_test_case_report(parsed, provider=provider)
        agent_token_usage["reporter_agent"] = reporter_token_usage
        
        # Print all test results
        print_test_results(parsed, tool_reported_bugs, manual_screenshots)
        
        # Save complete test case to run output folder
        test_case_path = run_output_dir / "test_case.json"
        
        # Create a dictionary with test case data including manual screenshots
        # Save original task steps or prompt string if available
        original_task_steps = []
        original_prompt_string = None
        try:
            current_task_obj = globals().get('task_obj', None)
            if current_task_obj and hasattr(current_task_obj, 'steps'):
                original_task_steps = [{"step_number": step.step_number, "step_action": step.step_action} for step in current_task_obj.steps]
        except:
            pass
        
        # Get the original prompt string if it was used
        try:
            original_prompt_string = globals().get('original_prompt_string', None)
        except:
            pass
        
        test_case_data = {
            "test_case_name": parsed.test_case_name if parsed.test_case_name else test_case_name,
            "timestamp": timestamp,
            "total_steps": len(parsed.steps),
            "total_bugs": len(parsed.bugs),
            "total_visual_bugs": len(parsed.visual_bugs),
            "total_action_steps": len(parsed.action_steps),
            "total_accessibility_issues": len(parsed.accessibility_issues) if hasattr(parsed, 'accessibility_issues') else 0,
            "screenshots": all_screenshots,  # Manual screenshots captured by callback
            "steps": [step.model_dump() for step in parsed.steps],
            "bugs": [],
            "visual_bugs": [],
            "action_steps": [action_step.model_dump() for action_step in parsed.action_steps],
            "accessibility_issues": [],
            "original_task_steps": original_task_steps if original_task_steps else None,  # Original task input steps (if Task object was used)
            "original_prompt_string": original_prompt_string  # Original prompt string (if string prompt was used)
        }
        
        # Map screenshots to step numbers (screenshots are in order of steps)
        screenshot_by_step = {}
        for idx, screenshot_path in enumerate(all_screenshots):
            # Screenshots are indexed starting from 0, steps start from 1
            screenshot_by_step[idx + 1] = screenshot_path
        
        # Add bugs with screenshot paths from history
        for bug in parsed.bugs:
            bug_dict = bug.model_dump()
            # Link screenshot based on the step number where bug occurred
            step_num = bug.step_number_where_bug_occured
            bug_dict['screenshot_path'] = screenshot_by_step.get(step_num, None)
            test_case_data["bugs"].append(bug_dict)
        
        # Add visual bugs
        for vbug in parsed.visual_bugs:
            test_case_data["visual_bugs"].append(vbug.model_dump())
        
        # Add accessibility issues
        if hasattr(parsed, 'accessibility_issues'):
            for issue in parsed.accessibility_issues:
                test_case_data["accessibility_issues"].append(issue.model_dump())
        
        # Save test case JSON
        with open(test_case_path, 'w') as f:
            json.dump(test_case_data, f, indent=2)
        
        print("\n" + "="*50)
        print("TEST CASE SAVED")
        print("="*50)
        print(f"✓ Test case saved to: {test_case_path}")
        
        # Save compiled test case report if generated successfully
        if test_case_report:
            # Add execution time to metadata
            test_case_report.metadata["total_execution_time_seconds"] = round(total_execution_time_seconds, 2)
            test_case_report.metadata["total_execution_time_minutes"] = round(total_execution_time_minutes, 2)
            test_case_report.metadata["execution_start_time"] = datetime.fromtimestamp(execution_start_time).strftime("%Y-%m-%d %H:%M:%S")
            test_case_report.metadata["execution_end_time"] = datetime.fromtimestamp(execution_end_time).strftime("%Y-%m-%d %H:%M:%S")
            
            # Add token usage to metadata (only for OpenAI-based agents: vision, accessibility, reporter)
            test_case_report.metadata["agent_token_usage"] = agent_token_usage
            
            # Calculate total tokens across OpenAI-based agents only
            total_tokens_all_agents = sum(
                agent_token_usage.get(agent, {}).get("total_tokens", 0)
                for agent in agent_token_usage.keys()
            )
            total_prompt_tokens = sum(
                agent_token_usage.get(agent, {}).get("prompt_tokens", 0)
                for agent in agent_token_usage.keys()
            )
            total_completion_tokens = sum(
                agent_token_usage.get(agent, {}).get("completion_tokens", 0)
                for agent in agent_token_usage.keys()
            )
            test_case_report.metadata["total_tokens_all_agents"] = total_tokens_all_agents
            test_case_report.metadata["total_prompt_tokens"] = total_prompt_tokens
            test_case_report.metadata["total_completion_tokens"] = total_completion_tokens
            
            report_path = run_output_dir / "report.json"
            with open(report_path, 'w') as f:
                json.dump(test_case_report.model_dump(), f, indent=2)
            print(f"✓ Test case report saved to: {report_path}")
            print(f"⏱️  Total execution time: {total_execution_time_minutes:.2f} minutes ({total_execution_time_seconds:.2f} seconds)")
            if total_tokens_all_agents > 0:
                print(f"💰 Total tokens used (OpenAI agents only): {total_tokens_all_agents} ({total_prompt_tokens} prompt + {total_completion_tokens} completion)")
                print(f"   Breakdown:")
                for agent_name, usage in agent_token_usage.items():
                    print(f"   - {agent_name}: {usage.get('total_tokens', 0)} tokens")
        else:
            print("⚠️ Warning: Test case report generation failed")
        
        # Display bug summary
        print_bug_summary(parsed)
        
        # Save separate bug report if bugs were reported via the tool
        if tool_reported_bugs:
            bug_report_path = run_output_dir / "bug_report.json"
            bug_reporter.export_to_json(str(bug_report_path))
        
        # Display screenshot summary
        print_screenshots_summary(manual_screenshots)
        