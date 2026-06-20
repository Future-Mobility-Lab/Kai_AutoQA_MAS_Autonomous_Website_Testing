from agent.output_schema.test_execution_schema import BugReport
from typing import List, Optional
import json
from datetime import datetime

class BugReporter:
    """Bug reporting utility for tracking defects during test execution."""
    
    def __init__(self):
        self.bug_reports: List[BugReport] = []

    def report_bug(
        self, 
        step_number: int, 
        description: str, 
        severity: int, 
        expected: str, 
        actual: str, 
        screenshot_path: Optional[str] = None
    ) -> BugReport:
        """
        Report a bug found during testing.
        
        Args:
            step_number: The step number where the bug occurred
            description: A concise description of the bug
            severity: Bug severity (1=Critical, 2=Major, 3=Moderate, 4=Minor, 5=Cosmetic)
            expected: What should have happened
            actual: What actually happened
            screenshot_path: Optional path to screenshot evidence
        
        Returns:
            The created BugReport instance
        """
        bug = BugReport(
            step_number_where_bug_occured=step_number,
            bug_description=description,
            severity=severity,
            expected_outcome=expected,
            actual_outcome=actual,
            screenshot_path=screenshot_path
        )
        self.bug_reports.append(bug)
        
        severity_labels = {
            1: "CRITICAL",
            2: "MAJOR",
            3: "MODERATE",
            4: "MINOR",
            5: "COSMETIC"
        }
        severity_label = severity_labels.get(severity, "UNKNOWN")
        
        print(f"🐛 Bug #{len(self.bug_reports)} recorded - [{severity_label}] Step {step_number}: {description}")
        return bug

    def get_all_bugs(self) -> List[BugReport]:
        """Get all reported bugs."""
        return self.bug_reports
    
    def get_bugs_by_severity(self, severity: int) -> List[BugReport]:
        """Get bugs filtered by severity level."""
        return [bug for bug in self.bug_reports if bug.severity == severity]
    
    def get_critical_bugs(self) -> List[BugReport]:
        """Get all critical bugs (severity 1)."""
        return self.get_bugs_by_severity(1)
    
    def get_bug_count(self) -> int:
        """Get total number of bugs reported."""
        return len(self.bug_reports)
    
    def get_bug_summary(self) -> dict:
        """Get a summary of all bugs grouped by severity."""
        summary = {
            "total": len(self.bug_reports),
            "by_severity": {
                "critical": len(self.get_bugs_by_severity(1)),
                "major": len(self.get_bugs_by_severity(2)),
                "moderate": len(self.get_bugs_by_severity(3)),
                "minor": len(self.get_bugs_by_severity(4)),
                "cosmetic": len(self.get_bugs_by_severity(5))
            }
        }
        return summary
    
    def clear_bugs(self):
        """Clear all reported bugs."""
        self.bug_reports.clear()
        print("All bug reports cleared.")
    
    def export_to_json(self, filepath: str):
        """
        Export all bugs to a JSON file.
        
        Args:
            filepath: Path where the JSON file will be saved
        """
        bugs_data = {
            "timestamp": datetime.now().isoformat(),
            "total_bugs": len(self.bug_reports),
            "summary": self.get_bug_summary(),
            "bugs": [bug.model_dump() for bug in self.bug_reports]
        }
        
        with open(filepath, 'w') as f:
            json.dump(bugs_data, f, indent=2)
        
        print(f"✓ Bug report exported to: {filepath}")
