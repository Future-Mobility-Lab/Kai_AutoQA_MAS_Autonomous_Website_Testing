from pydantic import BaseModel, Field
from typing import Optional

class AgentStep(BaseModel):
    step_number: int
    action_taken: str
    action_result: str
    memory: str
    next_goal : str
    
class Bug(BaseModel):
    severity: int
    bug_description: str
    step_number_where_bug_occured: int
    expected_outcome: str
    actual_outcome: str

class VisualBug(BaseModel):
    name: str = Field(..., description="Short name/title of the visual bug")
    description: str = Field(..., description="Detailed description of the visual issue")
    severity: int = Field(..., ge=1, le=5, description="Bug severity (1=Critical, 5=Cosmetic)")
    expected_outcome: str = Field(..., description="What the UI should look like")
    actual_outcome: str = Field(..., description="What the UI actually looks like")
    screenshot_path: str = Field(..., description="Path to the screenshot showing the bug")
    step_number: int = Field(..., description="Step number where this visual bug was found")

class ActionStep(BaseModel):
    """
    Represents a granular action taken by the agent during testing.
    Captures individual actions that may be part of a larger test step.
    """
    step_number: int = Field(..., description="Sequential step number for this action")
    action: list[str] = Field(..., description="List of action names (e.g., ['click_element', 'input_text'])")
    model_evaluation: str = Field(..., description="The model's evaluation/extracted content from this action")
    next_goal: str = Field(..., description="The next goal determined by the agent after this action")
    screenshot_path: str = Field(..., description="Path to screenshot taken after this action")
    timestamp: str = Field(..., description="Timestamp when this action was performed")
    page_html: str = Field(..., description="Path/filename to the stored HTML file (HTML content is stored in separate file)")
    
class AccessibilityIssue(BaseModel):
    issue_name: str = Field(..., description="Short, descriptive name/title of the accessibility issue (e.g., 'Missing Alt Text on Product Image')")
    description: str = Field(..., description="Detailed description of the accessibility problem, explaining what is wrong and how it affects users")
    severity: int = Field(..., ge=1, le=5, description="Issue severity rating (1=Critical, 2=Major, 3=Moderate, 4=Minor, 5=Cosmetic)")
    wcag_criterion: str = Field(..., description="WCAG 2.1 criterion ID that this issue violates (e.g., '1.1.1', '1.4.3', '2.1.1', '2.4.2', '3.2.4')")
    wcag_level: str = Field(..., description="WCAG compliance level required ('A', 'AA', or 'AAA'). Focus on 'AA' for Level AA compliance")
    element_location: str = Field(..., description="CSS selector, XPath, or descriptive location of the HTML element(s) where the issue occurs (e.g., '#search-form input[type=text]', 'img.product-image', 'button.submit-btn')")
    recommendation: str = Field(..., description="Specific, actionable recommendation on how to fix this accessibility issue (e.g., 'Add alt=\"Product name\" attribute to the img tag', 'Increase contrast ratio to meet 4.5:1 for normal text')")
    screenshot_path: str = Field(..., description="Path to the screenshot file showing the visual context where this accessibility issue occurs")
    step_number: int = Field(..., description="Step number (from ActionStep) where this accessibility issue was detected")

class TestCase(BaseModel):
    test_case_name: str = Field(default="", description="Name/identifier for this test case")
    steps: list[AgentStep]
    bugs: list[Bug]
    visual_bugs: list[VisualBug] = []
    action_steps: list[ActionStep] = []
    accessibility_issues: list[AccessibilityIssue] = []
    

class BugReport(BaseModel):
    step_number_where_bug_occured: int = Field(..., description="The step number where the bug occurred.")
    bug_description: str = Field(..., description="A concise summary of the issue.")
    severity: int = Field(..., ge=1, le=5, description="Bug severity based on predefined matrix (1=Critical, 5=Cosmetic).")
    expected_outcome: str = Field(..., description="What should have happened if there was no bug.")
    actual_outcome: str = Field(..., description="What actually happened during testing.")
    screenshot_path: Optional[str] = Field(None, description="Optional path to screenshot showing the bug evidence.")

class AccessibilityOccurrence(BaseModel):
    """Single occurrence of an accessibility issue at a specific location"""
    step_number: int = Field(..., description="Step number where this occurrence was found")
    element_location: str = Field(..., description="CSS selector, XPath, or descriptive location of the HTML element")
    screenshot_path: str = Field(..., description="Path to screenshot showing this occurrence")
    recommendation: str = Field(..., description="Specific recommendation for fixing this occurrence")

class CompiledBug(BaseModel):
    """Bug with compiled steps to reproduce"""
    severity: int = Field(..., description="Bug severity (1=Critical, 5=Cosmetic)")
    bug_description: str = Field(..., description="Bug description")
    step_number_where_bug_occured: int = Field(..., description="Step number where bug occurred")
    expected_outcome: str = Field(..., description="Expected outcome")
    actual_outcome: str = Field(..., description="Actual outcome")
    steps_to_reproduce: str = Field(..., description="Narrative steps to reproduce the bug, combining AgentStep and ActionStep information")
    related_agent_step: Optional[AgentStep] = Field(None, description="High-level AgentStep where bug occurred")
    related_action_steps: list[int] = Field(default_factory=list, description="List of action step numbers involved in reproducing the bug")

class BugOccurrence(BaseModel):
    """Single occurrence of a bug at a specific step"""
    step_number_where_bug_occured: int = Field(..., description="Step number where this bug occurrence was found")
    bug_description: str = Field(..., description="Specific description of this bug occurrence")
    expected_outcome: str = Field(..., description="Expected outcome for this occurrence")
    actual_outcome: str = Field(..., description="Actual outcome for this occurrence")
    steps_to_reproduce: str = Field(..., description="Steps to reproduce this specific bug occurrence")
    screenshot_path: Optional[str] = Field(None, description="Path to screenshot showing this bug occurrence")
    related_action_steps: list[int] = Field(default_factory=list, description="List of action step numbers involved in reproducing this bug")

class DeduplicatedBug(BaseModel):
    """Bug grouped by category with all occurrences"""
    bug_category: str = Field(..., description="Grouped category name (e.g., 'Button Not Responding', 'Form Validation Error', 'Navigation Link Broken')")
    description: str = Field(..., description="Generalized description of the bug type")
    severity: int = Field(..., ge=1, le=5, description="Highest severity in the group (1=Critical, 5=Cosmetic)")
    occurrences: list[BugOccurrence] = Field(..., description="All specific occurrences of this bug type")
    total_occurrences: int = Field(..., description="Total number of occurrences")

class DeduplicatedAccessibilityIssue(BaseModel):
    """Accessibility issue grouped by category with all occurrences"""
    issue_category: str = Field(..., description="Grouped category name (e.g., 'Missing Alt Text', 'Insufficient Color Contrast')")
    description: str = Field(..., description="Generalized description of the issue type")
    wcag_criterion: str = Field(..., description="WCAG 2.1 criterion ID (e.g., '1.1.1', '1.4.3')")
    wcag_level: str = Field(..., description="WCAG compliance level ('A', 'AA', or 'AAA')")
    severity: int = Field(..., ge=1, le=5, description="Highest severity in the group (1=Critical, 5=Cosmetic)")
    occurrences: list[AccessibilityOccurrence] = Field(..., description="All specific occurrences of this issue type")
    total_occurrences: int = Field(..., description="Total number of occurrences")

class TestCaseReport(BaseModel):
    """Compiled test case execution report"""
    test_case_name: str = Field(default="", description="Name/identifier for this test case")
    execution_summary: str = Field(..., description="Narrative summary of test execution based on ActionSteps")
    goal_completed: bool = Field(..., description="Whether the test goal/objective was completed successfully")
    total_action_steps: int = Field(..., description="Total number of action steps executed")
    compiled_bugs: list[CompiledBug] = Field(default_factory=list, description="Bugs with steps to reproduce (legacy, for backward compatibility)")
    deduplicated_bugs: list[DeduplicatedBug] = Field(default_factory=list, description="Bugs grouped and deduplicated by category")
    visual_bugs: list[VisualBug] = Field(default_factory=list, description="Visual bugs detected by vision agent")
    deduplicated_accessibility_issues: list[DeduplicatedAccessibilityIssue] = Field(default_factory=list, description="Accessibility issues grouped and deduplicated")
    timestamp: str = Field(..., description="Report generation timestamp")
    metadata: dict = Field(default_factory=dict, description="Additional metadata (test case ID, duration, etc.)")

class BugEvaluation(BaseModel):
    """Human evaluation of a reported bug"""
    bug_id: str = Field(..., description="Unique identifier for the bug (e.g., index or combination of bug_type and index)")
    bug_type: str = Field(..., description="Type of bug: 'regular' (from CompiledBug), 'visual' (from VisualBug), or 'deduplicated' (from DeduplicatedBug)")
    is_valid_bug: bool = Field(..., description="Ground truth: is this a real bug?")
    correct_severity: bool = Field(..., description="Is the severity rating accurate?")
    severity_discrepancy: Optional[int] = Field(None, description="Difference if severity is wrong (e.g., reported 2 but should be 3, so discrepancy = 1)")
    was_duplicated: Optional[bool] = Field(None, description="Was this bug a duplicate of another bug? (Only applicable to regular and visual bugs, not deduplicated bugs)")
    notes: str = Field(default="", description="Optional reviewer notes")

class AccessibilityIssueEvaluation(BaseModel):
    """Human evaluation of a reported accessibility issue"""
    issue_id: str = Field(..., description="Unique identifier for the accessibility issue (e.g., issue_category or combination of category + occurrence index)")
    is_valid_issue: bool = Field(..., description="Ground truth: is this a real accessibility issue?")
    correct_severity: bool = Field(..., description="Is the severity rating accurate?")
    severity_discrepancy: Optional[int] = Field(None, description="Difference if severity is wrong")
    correct_wcag_criterion: bool = Field(..., description="Is the WCAG criterion correctly identified?")
    correct_wcag_level: bool = Field(..., description="Is the WCAG level (A/AA/AAA) correct?")
    correct_element_location: bool = Field(..., description="Is the element location accurate?")
    notes: str = Field(default="", description="Optional reviewer notes")

class EvaluationResults(BaseModel):
    """Results of human evaluation of agent-generated test case report"""
    test_case_name: str = Field(default="", description="Name/identifier for this test case")
    test_case_report_path: str = Field(..., description="Path to the report being evaluated")
    reviewer_name: str = Field(default="", description="Name of the reviewer (optional)")
    review_date: str = Field(..., description="Timestamp when evaluation was performed")
    goal_completion_ground_truth: bool = Field(..., description="Human assessment of goal completion")
    goal_completion_predicted: bool = Field(..., description="Agent's prediction from report.goal_completed")
    main_bug_identified: bool = Field(default=False, description="Whether the system was able to identify the primary/main bug associated with the test case")
    bugs_missed: int = Field(default=0, description="Number of bugs that existed but were not reported by agents (false negatives)")
    bug_evaluations: list[BugEvaluation] = Field(default_factory=list, description="Evaluations for regular and visual bugs")
    accessibility_issue_evaluations: list[AccessibilityIssueEvaluation] = Field(default_factory=list, description="Evaluations for accessibility issues")
    metrics: dict = Field(default_factory=dict, description="Calculated metrics (accuracy, precision, recall, F1, confusion matrices)")
    
     