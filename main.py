#!/usr/bin/env python3
"""
Main entry point for running test cases using the web agent.
"""

import asyncio
import sys
import os

# Add agent directory to path for imports
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from agent.web_agent import run_test_case, run_test_case_from_prompt
from test_case_input.simple_test_case import get_task, get_all_task_names

async def run_single(task_name: str, arg_str: str = "", provider: str = "openai"):
    """
    Run a single test case by name.
    
    Args:
        task_name: Name of the task to run (e.g., "simple", "cart", "quantity")
        arg_str: Optional argument string to append to task_name. test_case_name will be "{task_name}_{arg_str}" if arg_str is provided, otherwise just "{task_name}".
        provider: LLM provider to use ("openai" or "gemini")
    """
    try:
        # Generate test_case_name as task_name + arg_str
        if arg_str:
            test_case_name = f"{task_name}_{arg_str}"
        else:
            test_case_name = task_name
        
        print(f"\n{'='*60}")
        print(f"🚀 Running task: {task_name} (test case: {test_case_name})")
        print(f"{'='*60}\n")
        
        task = get_task(task_name)
        await run_test_case(task, test_case_name=test_case_name, provider=provider)
        
        print(f"\n{'='*60}")
        print(f"✅ Completed task: {task_name}")
        print(f"{'='*60}\n")
    except KeyError as e:
        print(f"❌ Error: {e}")
        print(f"\nAvailable tasks: {', '.join(get_all_task_names())}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error running task '{task_name}': {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

async def run_all(arg_str: str = "", provider: str = "openai"):
    """
    Run all available test cases one by one.
    Each test case will use its task_name + arg_str as the test_case_name.
    
    Args:
        arg_str: Optional argument string to append to each task_name. test_case_name will be "{task_name}_{arg_str}" if arg_str is provided, otherwise just "{task_name}".
        provider: LLM provider to use ("openai" or "gemini")
    """
    task_names = get_all_task_names()
    
    if not task_names:
        print("⚠️ No tasks available to run.")
        return
    
    print(f"\n{'='*60}")
    print(f"🚀 Running all tasks: {', '.join(task_names)}")
    if arg_str:
        print(f"   Using arg_str: {arg_str}")
    print(f"{'='*60}\n")
    
    total_tasks = len(task_names)
    for index, task_name in enumerate(task_names, 1):
        # Generate test_case_name as task_name + arg_str
        if arg_str:
            test_case_name = f"{task_name}_{arg_str}"
        else:
            test_case_name = task_name
        
        print(f"\n📋 Task {index}/{total_tasks}: {task_name} (test case: {test_case_name})")
        print(f"{'-'*60}\n")
        
        try:
            task = get_task(task_name)
            await run_test_case(task, test_case_name=test_case_name, provider=provider)
            print(f"\n✅ Successfully completed task {index}/{total_tasks}: {task_name} (test case: {test_case_name})")
        except Exception as e:
            print(f"\n❌ Error in task {index}/{total_tasks} '{task_name}': {e}")
            import traceback
            traceback.print_exc()
            print(f"\n⚠️ Continuing with next task...\n")
        
        # Add a separator between tasks
        if index < total_tasks:
            print(f"\n{'='*60}\n")
    
    print(f"\n{'='*60}")
    print(f"✅ Completed running all {total_tasks} task(s)")
    print(f"{'='*60}\n")

async def run_prompt(prompt: str, test_case_name: str = "", provider: str = "openai"):
    """
    Run a test case using a string prompt.
    
    Args:
        prompt: String prompt describing the test case to execute
        test_case_name: Optional name/identifier for this test case. If not provided, defaults to empty string.
        provider: LLM provider to use ("openai" or "gemini")
    """
    try:
        print(f"\n{'='*60}")
        print(f"🚀 Running custom prompt (test case: {test_case_name if test_case_name else 'unnamed'})")
        print(f"{'='*60}\n")
        
        await run_test_case_from_prompt(prompt, test_case_name=test_case_name, provider=provider)
        
        print(f"\n{'='*60}")
        print(f"✅ Completed custom prompt execution")
        print(f"{'='*60}\n")
    except Exception as e:
        print(f"❌ Error running prompt: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

async def main():
    """Main function - swap between run_single(), run_all(), and run_prompt() by uncommenting the desired line."""
    
    # Choose provider: "openai", "gemini", or "claude"
    provider = "openai"  # Change to "openai", "gemini", or "claude"

    # --- Option 1: Run a single test case ---
    # await run_single("cart", arg_str="run_1", provider=provider)

    # --- Option 2: Run all test cases in batch ---
    await run_all(arg_str="run_1", provider=provider)
    # await run_all(arg_str="run_2", provider=provider)
    # await run_all(arg_str="run_3", provider=provider)
    
    # Run with a custom prompt (test_case_name parameter still available)
    # custom_prompt = "Navigate to the homepage and check if all navigation links are working correctly. Report any broken links."
    # await run_prompt(custom_prompt, test_case_name="navigation_test", provider=provider)

if __name__ == "__main__":
    asyncio.run(main())

