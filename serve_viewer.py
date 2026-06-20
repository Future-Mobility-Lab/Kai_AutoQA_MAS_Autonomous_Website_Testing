#!/usr/bin/env python3
"""
Simple HTTP server to view test case reports.
Serves both test_case_viewer.html (raw test cases) and test_case_report_viewer.html (compiled reports).
Allows loading JSON files from the results folder.
Also serves evaluation_tool.html for evaluating agent results.
"""

import http.server
import socketserver
import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Add agent directory to path for imports
agent_dir = os.path.join(os.path.dirname(__file__), 'agent')
sys.path.insert(0, agent_dir)

from evaluation_metrics import calculate_evaluation_metrics
from evaluation_tool import (
    save_evaluation,
    get_test_case_folder_from_report_path,
    load_evaluation,
    EvaluationResults
)

PORT = 8000

class TestCaseHandler(http.server.SimpleHTTPRequestHandler):
    """Custom handler to serve test cases and enable CORS"""
    
    def end_headers(self):
        # Enable CORS
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
        super().end_headers()
    
    def do_OPTIONS(self):
        """Handle CORS preflight requests"""
        self.send_response(200)
        self.end_headers()
    
    def do_POST(self):
        """Handle POST requests"""
        parsed_path = urlparse(self.path)
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length)
        
        try:
            # API endpoint to calculate metrics
            if parsed_path.path == '/api/calculate-metrics':
                # Process the request first, then send response headers only on success
                data = json.loads(post_data.decode('utf-8'))
                evaluation = EvaluationResults(**data)
                metrics = calculate_evaluation_metrics(evaluation)
                
                # Only send success response after processing completes
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(metrics).encode())
                return
            
            # API endpoint to save evaluation
            elif parsed_path.path == '/api/save-evaluation':
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                
                data = json.loads(post_data.decode('utf-8'))
                evaluation_data = data.get('evaluation', {})
                report_path = data.get('report_path', '')
                
                # Determine test case folder from report path
                test_case_folder = get_test_case_folder_from_report_path(report_path)
                if not test_case_folder:
                    # If report path is relative, construct full path
                    if 'results/' in report_path:
                        parts = report_path.split('/')
                        if len(parts) >= 2:
                            test_case_folder = Path('results') / parts[0]
                
                if not test_case_folder or not test_case_folder.exists():
                    # Try to find the folder from report_path
                    if '/' in report_path:
                        # Expected format: {test_case_name}_{timestamp}/report.json
                        folder_name = report_path.split('/')[0]
                        test_case_folder = Path('results') / folder_name
                    else:
                        test_case_folder = Path('results')
                
                evaluation = EvaluationResults(**evaluation_data)
                success = save_evaluation(evaluation, str(test_case_folder))
                
                if success:
                    eval_file = test_case_folder / 'evaluation.json'
                    response = {'success': True, 'path': str(eval_file)}
                else:
                    response = {'success': False, 'error': 'Failed to save evaluation'}
                
                self.wfile.write(json.dumps(response).encode())
                return
            
            else:
                self.send_response(404)
                self.end_headers()
                return
                
        except Exception as e:
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            error_response = {'error': str(e)}
            self.wfile.write(json.dumps(error_response).encode())
            return
    
    def do_GET(self):
        """Handle GET requests"""
        parsed_path = urlparse(self.path)
        
        # API endpoint to list all test cases (raw test cases)
        if parsed_path.path == '/api/test-cases':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            
            results_dir = Path('results')
            test_cases = []
            
            if results_dir.exists():
                # Look for test_case.json files in subfolders ({test_case_name}_{timestamp} format)
                for run_folder in sorted(results_dir.iterdir(), reverse=True):
                    if run_folder.is_dir():
                        test_case_file = run_folder / 'test_case.json'
                        if test_case_file.exists():
                            try:
                                with open(test_case_file, 'r') as f:
                                    data = json.load(f)
                                    test_cases.append({
                                        'filename': f"{run_folder.name}/test_case.json",
                                        'data': data
                                    })
                            except Exception as e:
                                print(f"Error loading {test_case_file}: {e}")
                
                # Also check for legacy files at root level (backward compatibility)
                for json_file in sorted(results_dir.glob('test_case_*.json'), reverse=True):
                    if '_report_' not in json_file.name:
                        try:
                            with open(json_file, 'r') as f:
                                data = json.load(f)
                                test_cases.append({
                                    'filename': json_file.name,
                                    'data': data
                                })
                        except Exception as e:
                            print(f"Error loading {json_file}: {e}")
            
            self.wfile.write(json.dumps(test_cases).encode())
            return
        
        # API endpoint to get all evaluations with metrics
        elif parsed_path.path == '/api/all-evaluations':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            
            results_dir = Path('results')
            evaluations = []
            
            if results_dir.exists():
                # Look for evaluation.json files in subfolders ({test_case_name}_{timestamp} format)
                for run_folder in sorted(results_dir.iterdir(), reverse=True):
                    if run_folder.is_dir():
                        eval_file = run_folder / 'evaluation.json'
                        if eval_file.exists():
                            try:
                                evaluation = load_evaluation(str(eval_file))
                                if evaluation:
                                    # Ensure metrics are calculated (they should already be in the file, but recalculate to be safe)
                                    evaluation.metrics = calculate_evaluation_metrics(evaluation)
                                    
                                    # Load report.json to get token usage and execution time
                                    report_file = run_folder / 'report.json'
                                    execution_time_seconds = None
                                    execution_time_minutes = None
                                    total_tokens = None
                                    
                                    if report_file.exists():
                                        try:
                                            with open(report_file, 'r', encoding='utf-8') as f:
                                                report_data = json.load(f)
                                                metadata = report_data.get('metadata', {})
                                                execution_time_seconds = metadata.get('total_execution_time_seconds')
                                                execution_time_minutes = metadata.get('total_execution_time_minutes')
                                                total_tokens = metadata.get('total_tokens_all_agents')
                                        except Exception as e:
                                            print(f"Error loading report metadata from {report_file}: {e}")
                                    
                                    eval_data = evaluation.model_dump()
                                    eval_data['execution_time_seconds'] = execution_time_seconds
                                    eval_data['execution_time_minutes'] = execution_time_minutes
                                    eval_data['total_tokens'] = total_tokens
                                    evaluations.append(eval_data)
                            except Exception as e:
                                print(f"Error loading evaluation from {eval_file}: {e}")
                                import traceback
                                traceback.print_exc()
            
            self.wfile.write(json.dumps({'evaluations': evaluations, 'total': len(evaluations)}).encode())
            return
        
        # API endpoint to list all test case reports (compiled reports)
        elif parsed_path.path == '/api/test-case-reports':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            
            results_dir = Path('results')
            reports = []
            
            if results_dir.exists():
                # Look for report.json files in subfolders ({test_case_name}_{timestamp} format)
                for run_folder in sorted(results_dir.iterdir(), reverse=True):
                    if run_folder.is_dir():
                        report_file = run_folder / 'report.json'
                        if report_file.exists():
                            try:
                                with open(report_file, 'r', encoding='utf-8') as f:
                                    data = json.load(f)
                                    # Verify it's a report (has execution_summary and either compiled_bugs or deduplicated_bugs)
                                    has_execution_summary = 'execution_summary' in data
                                    has_compiled_bugs = 'compiled_bugs' in data
                                    has_deduplicated_bugs = 'deduplicated_bugs' in data
                                    
                                    if has_execution_summary and (has_compiled_bugs or has_deduplicated_bugs):
                                        reports.append({
                                            'filename': f"{run_folder.name}/report.json",
                                            'data': data
                                        })
                                    else:
                                        # Log why report was skipped for debugging
                                        missing_fields = []
                                        if not has_execution_summary:
                                            missing_fields.append('execution_summary')
                                        if not has_compiled_bugs and not has_deduplicated_bugs:
                                            missing_fields.append('compiled_bugs or deduplicated_bugs')
                                        print(f"⚠️ Skipping {run_folder.name}/report.json - missing required fields: {', '.join(missing_fields)}")
                            except json.JSONDecodeError as e:
                                print(f"❌ Error: Invalid JSON in {report_file}: {e}")
                            except Exception as e:
                                print(f"❌ Error loading {report_file}: {e}")
                                import traceback
                                traceback.print_exc()
                
                # Also check for legacy files at root level (backward compatibility)
                for json_file in sorted(results_dir.glob('test_case_report_*.json'), reverse=True):
                    try:
                        with open(json_file, 'r') as f:
                            data = json.load(f)
                            # Verify it's a report (has execution_summary and compiled_bugs)
                            if 'execution_summary' in data and 'compiled_bugs' in data:
                                reports.append({
                                    'filename': json_file.name,
                                    'data': data
                                })
                    except Exception as e:
                        print(f"Error loading {json_file}: {e}")
            
            self.wfile.write(json.dumps(reports).encode())
            return
        
        # API endpoint to find MP4 video file for a test case folder
        elif parsed_path.path.startswith('/api/video/'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            
            # Extract folder name from path (e.g., /api/video/simple_v1_20251101_201137)
            folder_name = parsed_path.path.replace('/api/video/', '')
            if not folder_name:
                self.wfile.write(json.dumps({'video_path': None, 'error': 'No folder specified'}).encode())
                return
            
            results_dir = Path('results')
            folder_path = results_dir / folder_name
            
            if not folder_path.exists() or not folder_path.is_dir():
                self.wfile.write(json.dumps({'video_path': None, 'error': 'Folder not found'}).encode())
                return
            
            # Find the first MP4 file in the folder (there should only be one)
            mp4_files = list(folder_path.glob('*.mp4'))
            if mp4_files:
                # Return relative path from results directory
                video_path = f"results/{folder_name}/{mp4_files[0].name}"
                self.wfile.write(json.dumps({'video_path': video_path, 'filename': mp4_files[0].name}).encode())
            else:
                self.wfile.write(json.dumps({'video_path': None, 'error': 'No MP4 file found'}).encode())
            return
        
        # API endpoint to get original test case data (steps, action_steps) for a test case folder
        elif parsed_path.path.startswith('/api/test-case/'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            
            # Extract folder name from path (e.g., /api/test-case/simple_v1_20251101_201137)
            folder_name = parsed_path.path.replace('/api/test-case/', '')
            if not folder_name:
                self.wfile.write(json.dumps({'error': 'No folder specified'}).encode())
                return
            
            results_dir = Path('results')
            folder_path = results_dir / folder_name
            test_case_file = folder_path / 'test_case.json'
            
            if not test_case_file.exists():
                self.wfile.write(json.dumps({'error': 'Test case file not found'}).encode())
                return
            
            try:
                with open(test_case_file, 'r') as f:
                    test_case_data = json.load(f)
                # Return steps, action_steps, original_task_steps (if Task object was used), or original_prompt_string (if string prompt was used)
                response_data = {
                    'steps': test_case_data.get('steps', []),
                    'action_steps': test_case_data.get('action_steps', []),
                    'original_task_steps': test_case_data.get('original_task_steps'),  # Can be None if prompt string was used
                    'original_prompt_string': test_case_data.get('original_prompt_string')  # Can be None if Task object was used
                }
                self.wfile.write(json.dumps(response_data).encode())
            except Exception as e:
                self.wfile.write(json.dumps({'error': f'Error loading test case: {str(e)}'}).encode())
            return
        
        # Serve the evaluation tool at /evaluate
        elif parsed_path.path == '/evaluate' or parsed_path.path == '/evaluate/':
            self.path = '/evaluation_tool.html'
        
        # Serve the metrics dashboard at /metrics
        elif parsed_path.path == '/metrics' or parsed_path.path == '/metrics/':
            self.path = '/metrics_dashboard.html'
        
        # Serve the report viewer at /report
        elif parsed_path.path == '/report' or parsed_path.path == '/report/':
            self.path = '/test_case_report_viewer.html'
        
        # Serve the original viewer HTML at root
        elif parsed_path.path == '/' or parsed_path.path == '':
            self.path = '/test_case_viewer.html'
        
        # Default file serving
        return super().do_GET()

def main():
    """Start the server"""
    Handler = TestCaseHandler
    
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print("=" * 60)
        print("🚀 Test Case Viewer Server Started")
        print("=" * 60)
        print(f"\n📊 Available Viewers:")
        print(f"\n    📋 Raw Test Cases:")
        print(f"       http://localhost:{PORT}/")
        print(f"\n    📊 Compiled Reports:")
        print(f"       http://localhost:{PORT}/report")
        print(f"\n    ✅ Evaluation Tool:")
        print(f"       http://localhost:{PORT}/evaluate")
        print(f"\n    📊 Metrics Dashboard:")
        print(f"       http://localhost:{PORT}/metrics")
        print(f"\n💡 All viewers will automatically load files from the 'results' folder")
        print(f"\n🛑 Press Ctrl+C to stop the server\n")
        print("=" * 60)
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n\n🛑 Server stopped")

if __name__ == "__main__":
    main()

