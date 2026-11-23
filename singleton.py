import contextvars
import contextlib

singleton_registry = contextvars.ContextVar("singleton_registry", default=None)


@contextlib.contextmanager
def temporary_singleton_registry():
    """
    Context manager to temporarily set a new singleton registry.
    """
    new_registry = {}
    token = singleton_registry.set(new_registry)
    try:
        yield
    finally:
        singleton_registry.reset(token)


def singleton_function(func):
    """
    Decorator to make a function a singleton within the current context.
    """

    def wrapper(*args, **kwargs):
        registry = singleton_registry.get()
        if registry is None:
            raise RuntimeError(
                "No singleton registry is set. Use temporary_singleton_registry context manager."
            )
        try:
            key = (func, args, frozenset(kwargs.items()))
        except TypeError:
            raise TypeError("Arguments to singleton_function must be hashable.")
        if key not in registry:
            registry[key] = func(*args, **kwargs)
        return registry[key]

    return wrapper


class Singleton:
    """
    A class that ensures only one instance exists within the current context.
    """

    def __new__(cls, *args, **kwargs):
        registry = singleton_registry.get()
        if registry is None:
            raise RuntimeError(
                "No singleton registry is set. Use temporary_singleton_registry context manager."
            )
        if len(args) > 0 or len(kwargs) > 0:
            raise ValueError(
                "Singleton instances cannot be created with arguments. Implement a configuration method if needed."
            )
        if cls not in registry:
            instance = super().__new__(cls)
            registry[cls] = instance
        return registry[cls]


class TestSingleton(Singleton):
    def __init__(self):
        self.value = 42


@singleton_function
def test_singleton_function():
    return object()


try:
    should_fail = TestSingleton()
except RuntimeError as e:
    print(f"Expected error: {e}")

with temporary_singleton_registry():
    instance1 = TestSingleton()
    instance2 = TestSingleton()
    assert (
        instance1 is instance2
    ), "Instances should be the same within the same context."
    print(f"Singleton value: {instance1.value}")
    result1 = test_singleton_function()
    result2 = test_singleton_function()
    assert (
        result1 is result2
    ), "Singleton function results should be the same within the same context."
    print(f"Singleton function result: {result1}")

    try:
        unhashable_function = test_singleton_function(
            {}
        )  # This will raise a TypeError due to unhashable arguments
    except TypeError as e:
        print(f"Expected error: {e}")
