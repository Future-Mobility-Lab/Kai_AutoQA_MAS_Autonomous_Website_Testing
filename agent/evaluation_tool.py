"""
Evaluation tool for loading test case reports and managing human evaluations.
Provides functions to create evaluation templates, load/save evaluations, and integrate with the HTML interface.
"""

import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from pathlib import Path
from typing import Optional
import json
from datetime import datetime

from output_schema.test_execution_schema import (
    TestCaseReport,
    EvaluationResults,
    BugEvaluation,
    AccessibilityIssueEvaluation,
    CompiledBug,
    VisualBug,
    DeduplicatedBug,
    DeduplicatedAccessibilityIssue
)
from evaluation_metrics import calculate_evaluation_metrics


def load_report(report_path: str) -> Optional[TestCaseReport]:
    """
    Load a test case report from a JSON file.
    
    Args:
        report_path: Path to the report JSON file
        
    Returns:
        TestCaseReport object or None if loading fails
    """
    try:
        report_file = Path(report_path)
        if not report_file.exists():
            print(f"❌ Report file not found: {report_path}")
            return None
        
        with open(report_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Validate it's a report (must have execution_summary and either compiled_bugs or deduplicated_bugs)
        if 'execution_summary' not in data or ('compiled_bugs' not in data and 'deduplicated_bugs' not in data):
            print(f"❌ Invalid report format: {report_path}")
            return None
        
        report = TestCaseReport(**data)
        return report
        
    except Exception as e:
        print(f"❌ Error loading report: {e}")
        return None


def load_evaluation(evaluation_path: str) -> Optional[EvaluationResults]:
    """
    Load an evaluation result from a JSON file.
    
    Args:
        evaluation_path: Path to the evaluation JSON file
        
    Returns:
        EvaluationResults object or None if loading fails
    """
    try:
        eval_file = Path(evaluation_path)
        if not eval_file.exists():
            print(f"⚠️ Evaluation file not found: {evaluation_path}")
            return None
        
        with open(eval_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        evaluation = EvaluationResults(**data)
        return evaluation
        
    except Exception as e:
        print(f"❌ Error loading evaluation: {e}")
        return None


def get_test_case_folder_from_report_path(report_path: str) -> Optional[Path]:
    """
    Determine the test case folder from a report path.
    
    Expected format: 'results/{test_case_name}_{timestamp}/report.json'
    If report_path is a full path, extracts the folder correctly.
    
    Args:
        report_path: Path to the report file
        
    Returns:
        Path to the test case folder, or None if path is invalid
    """
    report_file = Path(report_path)
    
    # If it's an absolute path or relative path, get the parent directory
    parent_dir = report_file.parent
    
    # If parent is 'results', the report.json is directly in results/ (should not happen with new format)
    if parent_dir.name == 'results':
        return parent_dir
    
    # Otherwise, parent should be the test case folder ({test_case_name}_{timestamp} format)
    return parent_dir


def save_evaluation(evaluation: EvaluationResults, report_folder_path: str) -> bool:
    """
    Save evaluation results to evaluation.json in the test case folder.
    
    Args:
        evaluation: EvaluationResults object to save
        report_folder_path: Path to the test case folder (where report.json is located)
        
    Returns:
        True if successful, False otherwise
    """
    try:
        folder_path = Path(report_folder_path)
        folder_path.mkdir(parents=True, exist_ok=True)
        
        # Recalculate metrics before saving
        evaluation.metrics = calculate_evaluation_metrics(evaluation)
        
        # Save as evaluation.json
        eval_file = folder_path / 'evaluation.json'
        
        with open(eval_file, 'w', encoding='utf-8') as f:
            json.dump(evaluation.model_dump(), f, indent=2, ensure_ascii=False)
        
        print(f"✅ Evaluation saved: {eval_file}")
        return True
        
    except Exception as e:
        print(f"❌ Error saving evaluation: {e}")
        return False


def create_evaluation_from_report(report: TestCaseReport, report_path: str, reviewer_name: str = "") -> EvaluationResults:
    """
    Create an empty evaluation template from a test case report.
    
    Args:
        report: TestCaseReport object to create evaluation for
        report_path: Path to the report file (used to store in evaluation)
        reviewer_name: Optional reviewer name
        
    Returns:
        EvaluationResults object with empty evaluation templates for all bugs and accessibility issues
    """
    bug_evaluations = []
    
    # Include all bug types: deduplicated bugs, compiled bugs, and visual bugs
    
    # 1. Deduplicated bugs (new format)
    if hasattr(report, 'deduplicated_bugs') and report.deduplicated_bugs:
        for idx, deduplicated_bug in enumerate(report.deduplicated_bugs):
            # Sanitize bug_category for use in bug_id (similar to HTML sanitization)
            sanitized_category = deduplicated_bug.bug_category.lower().replace(' ', '_').replace('/', '_')
            sanitized_category = ''.join(c if c.isalnum() or c in ['_', '-'] else '_' for c in sanitized_category)
            bug_evaluations.append(BugEvaluation(
                bug_id=f"deduplicated_{idx}_{sanitized_category}",
                bug_type="deduplicated",
                is_valid_bug=False,  # Default, will be set by reviewer
                correct_severity=False,
                severity_discrepancy=None,
                was_duplicated=None,  # Not applicable for deduplicated bugs
                notes=""
            ))
    
    # 2. Compiled bugs (regular bugs from bug reporting tool)
    if hasattr(report, 'compiled_bugs') and report.compiled_bugs:
        for idx, compiled_bug in enumerate(report.compiled_bugs):
            bug_evaluations.append(BugEvaluation(
                bug_id=f"regular_{idx}",
                bug_type="regular",
                is_valid_bug=False,  # Default, will be set by reviewer
                correct_severity=False,
                severity_discrepancy=None,
                was_duplicated=False,  # Reviewer can mark if this bug was duplicated
                notes=""
            ))
    
    # 3. Visual bugs
    if hasattr(report, 'visual_bugs') and report.visual_bugs:
        for idx, visual_bug in enumerate(report.visual_bugs):
            bug_evaluations.append(BugEvaluation(
                bug_id=f"visual_{idx}",
                bug_type="visual",
                is_valid_bug=False,  # Default, will be set by reviewer
                correct_severity=False,
                severity_discrepancy=None,
                was_duplicated=False,  # Reviewer can mark if this bug was duplicated
                notes=""
            ))
    
    # Create accessibility issue evaluations
    accessibility_evaluations = []
    for idx, accessibility_issue in enumerate(report.deduplicated_accessibility_issues):
        accessibility_evaluations.append(AccessibilityIssueEvaluation(
            issue_id=f"accessibility_{idx}_{accessibility_issue.issue_category}",
            is_valid_issue=False,  # Default, will be set by reviewer
            correct_severity=False,
            severity_discrepancy=None,
            correct_wcag_criterion=False,
            correct_wcag_level=False,
            correct_element_location=False,
            notes=""
        ))
    
    # Create evaluation with defaults
    evaluation = EvaluationResults(
        test_case_name=report.test_case_name if hasattr(report, 'test_case_name') and report.test_case_name else "",
        test_case_report_path=report_path,
        reviewer_name=reviewer_name,
        review_date=datetime.now().strftime("%Y%m%d_%H%M%S"),
        goal_completion_ground_truth=report.goal_completed,  # Default to agent's prediction
        goal_completion_predicted=report.goal_completed,
        bug_evaluations=bug_evaluations,
        accessibility_issue_evaluations=accessibility_evaluations,
        metrics={}
    )
    
    return evaluation


def find_existing_evaluation(report_folder_path: str) -> Optional[Path]:
    """
    Check if an evaluation.json already exists in the test case folder.
    
    Args:
        report_folder_path: Path to the test case folder
        
    Returns:
        Path to evaluation.json if it exists, None otherwise
    """
    folder_path = Path(report_folder_path)
    eval_file = folder_path / 'evaluation.json'
    
    if eval_file.exists():
        return eval_file
    
    return None

