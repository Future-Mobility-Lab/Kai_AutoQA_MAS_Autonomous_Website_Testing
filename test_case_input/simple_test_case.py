from models.task_model import Task, Step

# Dictionary of tasks accessible by name
TASKS = {
    "simple": Task(
        steps=[
            Step(step_number=1, step_action="Verify that the page images is displayed correctly")
        ]
    ),
    "cart": Task(
        steps=[
            Step(step_number=1, step_action="Add any one product to the cart"),
            Step(step_number=2, step_action="Click the 'View cart' link on top of the page, or click 'Continue to Shipping' in the checkout details page"),
            Step(step_number=3, step_action="Verify the grand total is equal to the sum of all products in cart")
        ]
    ),
    "quantity": Task(
        steps=[
            Step(step_number=1, step_action="Add a single product to the cart"),
            Step(step_number=2, step_action="Click the 'View cart' link on top of the page, or click 'Continue to Shipping' in the checkout details page"),
            Step(step_number=3, step_action="Set the product's quantity to 3 or more"),
            Step(step_number=4, step_action="Click 'Update' below")
        ]
    ),
    "image": Task(
        steps=[
            Step(step_number=1, step_action="Click on the image of a product to enter product page"),
            Step(step_number=2, step_action="Find the 'Store Menu' section on the right side menu"),
            Step(step_number=3, step_action="Select the 'All Items' option from the 'Store Menu'"),
            Step(step_number=4, step_action="Verify that the page is displayed correctly")
        ]
    ),
    "manufacturer": Task(
        steps=[
            Step(step_number=1, step_action="Click on the image of a product to enter product page"),
            Step(step_number=2, step_action="Click on the 'Manufacturer' link in the product page"),
            Step(step_number=3, step_action="Verify that the page is displayed correctly")
        ]
    ),
    "signin": Task(
        steps=[
            Step(step_number=1, step_action="Click on the image of a product to enter product page"),
            Step(step_number=2, step_action="Scroll down to the bottom right side of the menu"),
            Step(step_number=3, step_action="Click on the 'Sign in' button to open the sign in page"),
            Step(step_number=4, step_action="Verify that the page is displayed correctly")
        ]
    ),
    "description": Task(
        steps=[
            Step(step_number=1, step_action="Click on the image of a product to enter product page"),
            Step(step_number=2, step_action="Verify that the description is displayed correctly")
        ]
    ),
    "crash": Task(
        steps=[
            Step(step_number=1, step_action="Scroll down and click on the image of the 'Denim Coat' product to enter product page"),
            Step(step_number=2, step_action="Choose the pink colour option"),
            Step(step_number=3, step_action="Increase the product quantity to 3"),
            Step(step_number=4, step_action="Verify that the page is displayed correctly")  
        ]
    ),
    "empty_cart": Task(
        steps=[
            Step(step_number=1, step_action="Add a single product to the cart"),
            Step(step_number=2, step_action="Ensure that you are in the shopping cart page. If not, Scroll down and click on the 'View cart' link on the bottom right side of the page,"),
            Step(step_number=3, step_action="Remove all products from the cart"),
            Step(step_number=4, step_action="Verify that the cart is empty, and that the page is displayed correctly")
        ]
    ),
    "hot_items": Task(
        steps=[
            Step(step_number=1, step_action="Click on any product image to enter product page"),
            Step(step_number=2, step_action="Open the product in the 'Hot Items' section on the right side menu"),
            Step(step_number=3, step_action="Verify that the page is displayed correctly")
        ]
    ),
    
    
}

def get_task(task_name: str) -> Task:
    """
    Get a task by name.
    
    Args:
        task_name: Name of the task (e.g., "simple", "cart", "quantity")
        
    Returns:
        Task object
        
    Raises:
        KeyError: If task name is not found
    """
    if task_name not in TASKS:
        available_tasks = ", ".join(TASKS.keys())
        raise KeyError(f"Task '{task_name}' not found. Available tasks: {available_tasks}")
    return TASKS[task_name]

def get_all_task_names() -> list[str]:
    """
    Get a list of all available task names.
    
    Returns:
        List of task names
    """
    return list(TASKS.keys())

# Backward compatibility functions
def simple_task() -> Task:
    """Backward compatibility function for simple task."""
    return get_task("simple")

def cart_task() -> Task:
    """Backward compatibility function for cart task."""
    return get_task("cart")

def quantity_task() -> Task:
    """Backward compatibility function for quantity task."""
    return get_task("quantity")