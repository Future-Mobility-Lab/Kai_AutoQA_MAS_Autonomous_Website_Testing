"""Console reporter for test execution results"""

from agent.output_schema.test_execution_schema import TestCase
from agent.tools.bug_report_tool import BugReporter


def print_test_results(parsed: TestCase, tool_reported_bugs: list, manual_screenshots: list):
    """Print comprehensive test execution results to console"""
    
    # Print test steps
    print("\n" + "="*50)
    print("TEST EXECUTION STEPS")
    print("="*50)
    for step in parsed.steps:
        print('\n--------------------------------')
        print(f'Step Number: {step.step_number}')
        if hasattr(step, 'action_taken') and step.action_taken:
            print(f'Action Taken: {step.action_taken}')
        else:
            if not hasattr(step, 'action_taken'):
                print(f'⚠️ Warning: Step {step.step_number} missing action_taken attribute')
        print(f'Action Result: {step.action_result}')
        print(f'Memory: {step.memory}')
        print(f'Next Goal: {step.next_goal}')
    
    # Print all bugs (now merged)
    print("\n" + "="*50)
    print("ALL BUGS FOUND")
    print("="*50)
    if parsed.bugs:
        for i, bug in enumerate(parsed.bugs, 1):
            print(f'\n--- Bug #{i} ---')
            print(f'Severity: {bug.severity}')
            print(f'Description: {bug.bug_description}')
            print(f'Step Number: {bug.step_number_where_bug_occured}')
            print(f'Expected Outcome: {bug.expected_outcome}')
            print(f'Actual Outcome: {bug.actual_outcome}')
            
            # If there's a corresponding bug report with screenshot, show it
            for bug_report in tool_reported_bugs:
                if (bug_report.bug_description == bug.bug_description and 
                    bug_report.step_number_where_bug_occured == bug.step_number_where_bug_occured):
                    if bug_report.screenshot_path:
                        print(f'Screenshot: {bug_report.screenshot_path}')
                    break
    else:
        print("\nNo bugs found.")
    
    # Print visual bugs
    print("\n" + "="*50)
    print("VISUAL BUGS (AI Vision Analysis)")
    print("="*50)
    if parsed.visual_bugs:
        for i, vbug in enumerate(parsed.visual_bugs, 1):
            print(f'\n--- Visual Bug #{i} ---')
            print(f'Name: {vbug.name}')
            print(f'Severity: {vbug.severity}')
            print(f'Description: {vbug.description}')
            print(f'Step Number: {vbug.step_number}')
            print(f'Expected Outcome: {vbug.expected_outcome}')
            print(f'Actual Outcome: {vbug.actual_outcome}')
            print(f'Screenshot: {vbug.screenshot_path}')
    else:
        print("\nNo visual bugs detected.")
    
    # Print action steps
    print("\n" + "="*50)
    print("GRANULAR ACTION STEPS")
    print("="*50)
    if parsed.action_steps:
        for action_step in parsed.action_steps:
            print(f'\n--- Action Step #{action_step.step_number} ---')
            action_display = ", ".join(action_step.action) if action_step.action else "unknown"
            print(f'Actions: {action_display}')
            print(f'Timestamp: {action_step.timestamp}')
            if action_step.model_evaluation:
                eval_preview = action_step.model_evaluation[:150] + "..." if len(action_step.model_evaluation) > 150 else action_step.model_evaluation
                print(f'Model Evaluation: {eval_preview}')
            print(f'Next Goal: {action_step.next_goal}')
            print(f'Screenshot: {action_step.screenshot_path}')
    else:
        print("\nNo action steps recorded.")
    
    # Print accessibility issues
    print("\n" + "="*50)
    print("ACCESSIBILITY ISSUES (WCAG 2.1 AA Compliance)")
    print("="*50)
    if hasattr(parsed, 'accessibility_issues') and parsed.accessibility_issues:
        for i, issue in enumerate(parsed.accessibility_issues, 1):
            print(f'\n--- Accessibility Issue #{i} ---')
            print(f'Issue Name: {issue.issue_name}')
            print(f'Severity: {issue.severity}')
            print(f'WCAG Criterion: {issue.wcag_criterion} (Level {issue.wcag_level})')
            print(f'Description: {issue.description}')
            print(f'Element Location: {issue.element_location}')
            print(f'Recommendation: {issue.recommendation}')
            print(f'Step Number: {issue.step_number}')
            print(f'Screenshot: {issue.screenshot_path}')
    else:
        print("\nNo accessibility issues detected.")


def print_bug_summary(parsed: TestCase):
    """Print overall bug summary with severity breakdown"""
    
    print("\n" + "="*50)
    print("OVERALL BUG SUMMARY")
    print("="*50)
    
    # Count bugs by severity
    bug_severity_count = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for bug in parsed.bugs:
        bug_severity_count[bug.severity] = bug_severity_count.get(bug.severity, 0) + 1
    
    # Count visual bugs by severity
    visual_bug_severity_count = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for vbug in parsed.visual_bugs:
        visual_bug_severity_count[vbug.severity] = visual_bug_severity_count.get(vbug.severity, 0) + 1
    
    print(f"\n📊 Regular Bugs (Web Agent): {len(parsed.bugs)}")
    print(f"  Critical (1): {bug_severity_count[1]}")
    print(f"  Major (2):    {bug_severity_count[2]}")
    print(f"  Moderate (3): {bug_severity_count[3]}")
    print(f"  Minor (4):    {bug_severity_count[4]}")
    print(f"  Cosmetic (5): {bug_severity_count[5]}")
    
    print(f"\n🔍 Visual Bugs (Vision Agent): {len(parsed.visual_bugs)}")
    print(f"  Critical (1): {visual_bug_severity_count[1]}")
    print(f"  Major (2):    {visual_bug_severity_count[2]}")
    print(f"  Moderate (3): {visual_bug_severity_count[3]}")
    print(f"  Minor (4):    {visual_bug_severity_count[4]}")
    print(f"  Cosmetic (5): {visual_bug_severity_count[5]}")
    
    # Count accessibility issues by severity
    accessibility_severity_count = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    if hasattr(parsed, 'accessibility_issues'):
        for issue in parsed.accessibility_issues:
            accessibility_severity_count[issue.severity] = accessibility_severity_count.get(issue.severity, 0) + 1
    
    total_accessibility = len(parsed.accessibility_issues) if hasattr(parsed, 'accessibility_issues') else 0
    print(f"\n♿ Accessibility Issues (WCAG 2.1 AA): {total_accessibility}")
    print(f"  Critical (1): {accessibility_severity_count[1]}")
    print(f"  Major (2):    {accessibility_severity_count[2]}")
    print(f"  Moderate (3): {accessibility_severity_count[3]}")
    print(f"  Minor (4):    {accessibility_severity_count[4]}")
    print(f"  Cosmetic (5): {accessibility_severity_count[5]}")
    
    total_all = len(parsed.bugs) + len(parsed.visual_bugs) + total_accessibility
    print(f"\n🎯 Total Issues Found: {total_all}")


def print_screenshots_summary(manual_screenshots: list):
    """Print screenshot summary"""
    
    print("\n" + "="*50)
    print("SCREENSHOTS")
    print("="*50)
    print(f"\n📸 Screenshots captured: {len(manual_screenshots)}")
    for p in manual_screenshots:
        print(f"  {p}")

