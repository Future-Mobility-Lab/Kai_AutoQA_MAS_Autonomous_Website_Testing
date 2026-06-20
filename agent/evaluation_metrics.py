"""
Metrics calculation for evaluation results.
Computes confusion matrices, accuracy, precision, recall, F1 scores, and other evaluation metrics.
"""

from typing import Dict, Any
from output_schema.test_execution_schema import EvaluationResults, BugEvaluation, AccessibilityIssueEvaluation


def calculate_evaluation_metrics(evaluation: EvaluationResults) -> Dict[str, Any]:
    """
    Calculate comprehensive evaluation metrics from evaluation results.
    
    Args:
        evaluation: EvaluationResults object containing human assessments
        
    Returns:
        Dictionary containing all calculated metrics
    """
    metrics = {}
    
    # Goal completion metrics
    goal_metrics = _calculate_goal_completion_metrics(evaluation)
    metrics['goal_completion'] = goal_metrics
    
    # Bug reporting metrics
    bug_metrics = _calculate_bug_metrics(evaluation)
    metrics['bug_reporting'] = bug_metrics
    
    # Accessibility issue reporting metrics
    accessibility_metrics = _calculate_accessibility_metrics(evaluation)
    metrics['accessibility_issues'] = accessibility_metrics
    
    # Overall combined metrics
    combined_metrics = _calculate_combined_metrics(evaluation, bug_metrics, accessibility_metrics)
    metrics['overall'] = combined_metrics
    
    return metrics


def _calculate_goal_completion_metrics(evaluation: EvaluationResults) -> Dict[str, Any]:
    """Calculate goal completion confusion matrix and metrics"""
    predicted = evaluation.goal_completion_predicted
    ground_truth = evaluation.goal_completion_ground_truth
    
    # Confusion matrix
    tp = 1 if predicted and ground_truth else 0
    fp = 1 if predicted and not ground_truth else 0
    tn = 1 if not predicted and not ground_truth else 0
    fn = 1 if not predicted and ground_truth else 0
    
    total = tp + fp + tn + fn
    
    # Calculate metrics
    accuracy = (tp + tn) / total if total > 0 else 0.0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    
    return {
        'confusion_matrix': {
            'true_positive': tp,
            'false_positive': fp,
            'true_negative': tn,
            'false_negative': fn,
            'total': total
        },
        'accuracy': accuracy,
        'precision': precision,
        'recall': recall,
        'f1_score': f1
    }


def _calculate_bug_metrics(evaluation: EvaluationResults) -> Dict[str, Any]:
    """Calculate bug reporting metrics (excluding duplicate bugs)"""
    bug_evaluations = evaluation.bug_evaluations
    
    if not bug_evaluations:
        return {
            'total_bugs': 0,
            'total_bugs_including_duplicates': 0,
            'duplicate_bugs': 0,
            'valid_bugs': 0,
            'false_positives': 0,
            'precision': 0.0,
            'severity_accuracy': 0.0,
            'average_severity_discrepancy': 0.0,
            'duplication_rate': 0.0,
            'by_type': {}
        }
    
    # Separate bugs that can be duplicates (regular and visual) from deduplicated bugs
    bugs_that_can_be_duplicates = [b for b in bug_evaluations if b.bug_type in ['regular', 'visual']]
    deduplicated_bugs = [b for b in bug_evaluations if b.bug_type == 'deduplicated']
    
    # Count duplicates (bugs marked as was_duplicated = True)
    duplicate_bugs = [b for b in bugs_that_can_be_duplicates if b.was_duplicated is True]
    non_duplicate_bugs = [b for b in bugs_that_can_be_duplicates if b.was_duplicated is not True]
    
    # Combine non-duplicate bugs with deduplicated bugs for main metrics
    bugs_for_metrics = non_duplicate_bugs + deduplicated_bugs
    
    # Duplication rate calculation (only for regular and visual bugs)
    total_bugs_that_can_be_duplicates = len(bugs_that_can_be_duplicates)
    duplicate_count = len(duplicate_bugs)
    duplication_rate = (duplicate_count / total_bugs_that_can_be_duplicates * 100) if total_bugs_that_can_be_duplicates > 0 else 0.0
    
    # Overall metrics (excluding duplicates)
    total_bugs = len(bugs_for_metrics)
    valid_bugs = sum(1 for b in bugs_for_metrics if b.is_valid_bug)
    false_positives = total_bugs - valid_bugs
    precision = valid_bugs / total_bugs if total_bugs > 0 else 0.0
    
    # Severity accuracy (excluding duplicates and invalid bugs/false positives)
    # Only calculate severity accuracy for valid bugs - invalid bugs (false positives) don't have meaningful severity
    bugs_with_severity_check = [b for b in bugs_for_metrics if b.is_valid_bug]
    correct_severity_count = sum(1 for b in bugs_with_severity_check if b.correct_severity)
    severity_accuracy = correct_severity_count / len(bugs_with_severity_check) if bugs_with_severity_check else 0.0
    
    # Average severity discrepancy (excluding duplicates and invalid bugs)
    # Only consider severity discrepancies for valid bugs where severity was marked as incorrect
    discrepancies = [b.severity_discrepancy for b in bugs_with_severity_check if b.severity_discrepancy is not None and not b.correct_severity]
    avg_severity_discrepancy = sum(abs(d) for d in discrepancies) / len(discrepancies) if discrepancies else 0.0
    
    # Confusion matrix (excluding duplicates)
    tp = valid_bugs
    fp = false_positives
    # Get false negatives from evaluation (bugs that existed but weren't reported)
    fn = evaluation.bugs_missed if hasattr(evaluation, 'bugs_missed') else 0
    # True negatives are not meaningful for bug detection (can't know bugs that don't exist)
    tn = None
    
    # Calculate recall and F1 with false negatives
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1_score = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    
    # By type breakdown (excluding duplicates)
    by_type = {}
    for bug_type in ['regular', 'visual', 'deduplicated']:
        type_bugs = [b for b in bugs_for_metrics if b.bug_type == bug_type]
        if type_bugs:
            type_valid = sum(1 for b in type_bugs if b.is_valid_bug)
            type_valid_bugs = [b for b in type_bugs if b.is_valid_bug]
            type_severity_correct = sum(1 for b in type_valid_bugs if b.correct_severity)
            type_severity_accuracy = type_severity_correct / len(type_valid_bugs) if type_valid_bugs else 0.0
            by_type[bug_type] = {
                'total': len(type_bugs),
                'valid': type_valid,
                'false_positives': len(type_bugs) - type_valid,
                'precision': type_valid / len(type_bugs) if type_bugs else 0.0,
                'severity_accuracy': type_severity_accuracy  # Only for valid bugs
            }
    
    return {
        'total_bugs': total_bugs,  # Excluding duplicates
        'total_bugs_including_duplicates': len(bug_evaluations),  # All bugs including duplicates
        'duplicate_bugs': duplicate_count,
        'valid_bugs': valid_bugs,
        'false_positives': false_positives,
        'confusion_matrix': {
            'true_positive': tp,
            'false_positive': fp,
            'true_negative': tn,  # Not meaningful for bug detection
            'false_negative': fn  # From bugs_missed field
        },
        'precision': precision,
        'recall': recall,
        'f1_score': f1_score,
        'false_positive_rate': fp / total_bugs if total_bugs > 0 else 0.0,
        'false_negative_rate': fn / (tp + fn) if (tp + fn) > 0 else 0.0,
        'severity_accuracy': severity_accuracy,  # Only calculated for valid bugs (false positives excluded)
        'valid_bugs_for_severity_check': len(bugs_with_severity_check),  # Number of valid bugs used for severity accuracy
        'average_severity_discrepancy': avg_severity_discrepancy,  # Only for valid bugs with incorrect severity
        'duplication_rate': duplication_rate,  # Percentage of regular/visual bugs that were duplicates
        'by_type': by_type
    }


def _calculate_accessibility_metrics(evaluation: EvaluationResults) -> Dict[str, Any]:
    """Calculate accessibility issue reporting metrics"""
    issue_evaluations = evaluation.accessibility_issue_evaluations
    
    if not issue_evaluations:
        return {
            'total_issues': 0,
            'valid_issues': 0,
            'false_positives': 0,
            'precision': 0.0,
            'severity_accuracy': 0.0,
            'wcag_criterion_accuracy': 0.0,
            'wcag_level_accuracy': 0.0,
            'element_location_accuracy': 0.0,
            'average_severity_discrepancy': 0.0
        }
    
    # Overall metrics
    total_issues = len(issue_evaluations)
    valid_issues = sum(1 for i in issue_evaluations if i.is_valid_issue)
    false_positives = total_issues - valid_issues
    precision = valid_issues / total_issues if total_issues > 0 else 0.0
    
    # For accuracy metrics, only consider valid issues
    valid_issue_evals = [i for i in issue_evaluations if i.is_valid_issue]
    
    # Severity accuracy
    correct_severity_count = sum(1 for i in valid_issue_evals if i.correct_severity)
    severity_accuracy = correct_severity_count / len(valid_issue_evals) if valid_issue_evals else 0.0
    
    # WCAG criterion accuracy
    correct_criterion_count = sum(1 for i in valid_issue_evals if i.correct_wcag_criterion)
    wcag_criterion_accuracy = correct_criterion_count / len(valid_issue_evals) if valid_issue_evals else 0.0
    
    # WCAG level accuracy
    correct_level_count = sum(1 for i in valid_issue_evals if i.correct_wcag_level)
    wcag_level_accuracy = correct_level_count / len(valid_issue_evals) if valid_issue_evals else 0.0
    
    # Element location accuracy
    correct_location_count = sum(1 for i in valid_issue_evals if i.correct_element_location)
    element_location_accuracy = correct_location_count / len(valid_issue_evals) if valid_issue_evals else 0.0
    
    # Average severity discrepancy
    discrepancies = [i.severity_discrepancy for i in valid_issue_evals if i.severity_discrepancy is not None and not i.correct_severity]
    avg_severity_discrepancy = sum(abs(d) for d in discrepancies) / len(discrepancies) if discrepancies else 0.0
    
    # Confusion matrix
    tp = valid_issues
    fp = false_positives
    # TN and FN require ground truth
    
    return {
        'total_issues': total_issues,
        'valid_issues': valid_issues,
        'false_positives': false_positives,
        'confusion_matrix': {
            'true_positive': tp,
            'false_positive': fp,
            'true_negative': None,  # Requires ground truth
            'false_negative': None  # Requires ground truth
        },
        'precision': precision,
        'false_positive_rate': fp / total_issues if total_issues > 0 else 0.0,
        'severity_accuracy': severity_accuracy,
        'wcag_criterion_accuracy': wcag_criterion_accuracy,
        'wcag_level_accuracy': wcag_level_accuracy,
        'element_location_accuracy': element_location_accuracy,
        'average_severity_discrepancy': avg_severity_discrepancy
    }


def _calculate_combined_metrics(
    evaluation: EvaluationResults,
    bug_metrics: Dict[str, Any],
    accessibility_metrics: Dict[str, Any]
) -> Dict[str, Any]:
    """Calculate overall combined metrics across all issue types"""
    total_issues_reported = bug_metrics['total_bugs'] + accessibility_metrics['total_issues']
    total_valid_issues = bug_metrics['valid_bugs'] + accessibility_metrics['valid_issues']
    total_false_positives = bug_metrics['false_positives'] + accessibility_metrics['false_positives']
    
    overall_precision = total_valid_issues / total_issues_reported if total_issues_reported > 0 else 0.0
    
    # Combined F1 would require recall (need ground truth for FN)
    
    return {
        'total_issues_reported': total_issues_reported,
        'total_valid_issues': total_valid_issues,
        'total_false_positives': total_false_positives,
        'overall_precision': overall_precision,
        'overall_false_positive_rate': total_false_positives / total_issues_reported if total_issues_reported > 0 else 0.0
    }


def generate_confusion_matrix_tables(metrics: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format confusion matrices as HTML-friendly structured data.
    
    Args:
        metrics: Metrics dictionary from calculate_evaluation_metrics
        
    Returns:
        Dictionary with formatted confusion matrix tables
    """
    tables = {}
    
    # Goal completion confusion matrix
    if 'goal_completion' in metrics and 'confusion_matrix' in metrics['goal_completion']:
        cm = metrics['goal_completion']['confusion_matrix']
        tables['goal_completion'] = {
            'title': 'Goal Completion',
            'headers': ['', 'Predicted: Completed', 'Predicted: Not Completed'],
            'rows': [
                ['Actual: Completed', cm['true_positive'], cm['false_negative']],
                ['Actual: Not Completed', cm['false_positive'], cm['true_negative']]
            ],
            'total': cm['total']
        }
    
    # Bug reporting confusion matrix
    if 'bug_reporting' in metrics and 'confusion_matrix' in metrics['bug_reporting']:
        cm = metrics['bug_reporting']['confusion_matrix']
        tables['bug_reporting'] = {
            'title': 'Bug Reporting',
            'headers': ['', 'Reported', 'Not Reported'],
            'rows': [
                ['Valid Bug', cm['true_positive'], cm['false_negative'] or 'N/A'],
                ['Not a Bug', cm['false_positive'], cm['true_negative'] or 'N/A']
            ],
            'total': metrics['bug_reporting']['total_bugs']
        }
    
    # Accessibility issue confusion matrix
    if 'accessibility_issues' in metrics and 'confusion_matrix' in metrics['accessibility_issues']:
        cm = metrics['accessibility_issues']['confusion_matrix']
        tables['accessibility_issues'] = {
            'title': 'Accessibility Issue Reporting',
            'headers': ['', 'Reported', 'Not Reported'],
            'rows': [
                ['Valid Issue', cm['true_positive'], cm['false_negative'] or 'N/A'],
                ['Not an Issue', cm['false_positive'], cm['true_negative'] or 'N/A']
            ],
            'total': metrics['accessibility_issues']['total_issues']
        }
    
    return tables

