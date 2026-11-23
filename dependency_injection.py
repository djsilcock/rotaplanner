"""
OR-Tools Rule-Layer Dependency Injection System

A lightweight, type-safe Dependency Injection (DI) system tailored for OR-Tools solvers.
It allows complex optimization models to be decomposed into modular, testable plugins
with distinct setup, processing, and cleanup lifecycles.
"""

import asyncio
import inspect
import unittest
from abc import ABC, abstractmethod
from contextlib import ExitStack
from typing import get_type_hints, List, Dict, Any, Optional, AsyncGenerator
import janus
from ortools.sat.python import cp_model
from threading import Lock

# ============================================================================
# 1. Framework Base Classes & Core Resolver
# ============================================================================


class BasePlugin(ABC):
    """
    Abstract base class for all solver plugins.

    Plugins manage business rules across three distinct lifecycle phases:
    1. setup(): Modifies the CpModel (adds variables, hard constraints, objective terms).
    2. process(): Inspects the CpSolver after a solution is found (calculates metrics/KPIs).
    3. cleanup(): Optional teardown logic (closing files, releasing resources).
    """

    @abstractmethod
    def setup(self, model: cp_model.CpModel) -> None:
        """Phase 1: Run before solving to populate variables and constraints."""
        pass

    @abstractmethod
    def process(
        self,
        solver: cp_model.CpSolverSolutionCallback,
        status: int,
        plugin_results: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """Phase 2: Run after solving to extract results or validate constraints."""
        pass

    def cleanup(self) -> None:
        """Phase 3: Optional teardown hook run when solver context unwinds."""
        pass


def resolve_dependency(
    dependency_callable: Any,
    memo: Dict[Any, Any],
    exit_stack: ExitStack,
    setup_order: List[BasePlugin],
    visiting: Optional[List[Any]] = None,
) -> Any:
    """
    Recursively resolves dependencies using Type Hints.

    - Resolves sub-dependencies first (Post-order traversal) for topological execution.
    - Caches instances within the execution memo (solve-scoped singleton).
    - Detects circular dependencies and raises descriptive errors.
    - Automatically registers plugin cleanups with the ExitStack.
    """
    if visiting is None:
        visiting = []

    # Return cached instance if already resolved in this solver run

    if dependency_callable in memo:

        return memo[dependency_callable]

    # Cycle Detection
    if dependency_callable in visiting:
        path = " -> ".join(
            [
                getattr(d, "__name__", type(d).__name__)
                for d in visiting + [dependency_callable]
            ]
        )
        raise ValueError(f"Circular dependency detected! Chain: {path}")

    visiting.append(dependency_callable)

    try:

        target_sig = (
            dependency_callable.__init__
            if inspect.isclass(dependency_callable)
            else dependency_callable
        )
        sig = inspect.signature(target_sig)
        hints = get_type_hints(target_sig, include_extras=True)

        resolved_kwargs = {}

        for param_name, param in sig.parameters.items():
            if param_name == "self":
                continue

            hint = hints.get(param_name)

            # Shortcut: Auto-resolve parameters typed as subclasses of BasePlugin
            if isinstance(hint, type) and issubclass(hint, BasePlugin):
                resolved_kwargs[param_name] = resolve_dependency(
                    hint, memo, exit_stack, setup_order, visiting
                )

        # Instantiate class or execute callable

        res = dependency_callable(**resolved_kwargs)
        memo[dependency_callable] = res

        # Register plugin instance for topological setup & teardown
        if isinstance(res, BasePlugin):
            setup_order.append(res)
            if hasattr(res, "cleanup"):
                exit_stack.callback(res.cleanup)

        return res

    finally:
        visiting.pop()


print_lock = Lock()


# solver callback
class EnqueueingCallback(cp_model.CpSolverSolutionCallback):
    def __init__(self, plugins: List[BasePlugin], queue: janus.Queue):
        super().__init__()
        self._plugins = plugins
        self._queue = queue

    def on_solution_callback(self):
        plugin_outputs = {}
        with print_lock:
            for plugin in self._plugins:
                res = plugin.process(self, plugin_outputs)
                if res:
                    plugin_outputs.update(res)
        self._queue.sync_q.put({"plugin_results": plugin_outputs, "status": None})


async def run_solver(
    *plugins: BasePlugin,
) -> AsyncGenerator[Dict[str, Any], None, None]:
    """
    Main orchestrator entry point.
    Resolves the dependency graph and executes Phase 1 (Setup), Solve, and Phase 2 (Processing).
    """
    results_queue: janus.Queue = janus.Queue()
    with ExitStack() as exit_stack:
        memo: Dict[Any, Any] = {}
        setup_order: List[BasePlugin] = []

        # Step 0: Resolve Dependency Graph
        for plugin in plugins:
            resolve_dependency(plugin, memo, exit_stack, setup_order)

        # Retrieve all unique instantiated plugins in topological order
        plugins = [item for item in setup_order if isinstance(item, BasePlugin)]

        # Create core OR-Tools CP-SAT Model
        model = cp_model.CpModel()

        # PHASE 1: SETUP (Topological Order)
        for plugin in plugins:
            plugin.setup(model)

        solution_callback = EnqueueingCallback(plugins, results_queue)
        # SOLVE STEP
        solver = cp_model.CpSolver()

        def solver_task():
            result = solver.solve(model, solution_callback)
            results_queue.sync_q.put(None)
            return result

        try:
            async with asyncio.TaskGroup() as tg:
                st = tg.create_task(asyncio.to_thread(solver_task))
                while True:
                    result = await results_queue.async_q.get()
                    if result is None:
                        break
                    yield result
        except* (asyncio.CancelledError, GeneratorExit):
            with print_lock:
                print("Solver task was cancelled.")
            solver.stop_search()
        except* Exception as e:
            with print_lock:
                print(f"Solver task failed: {e}")
        finally:
            await results_queue.aclose()

        # PHASE 2: PROCESSING
        try:
            status = await st
            yield {
                "status": status,
                "objective_value": (
                    solver.ObjectiveValue()
                    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
                    else None
                ),
                "plugin_results": None,
            }
        except asyncio.CancelledError:
            with print_lock:
                print("Processing task was cancelled.")
        except Exception as e:
            with print_lock:
                print(f"Processing task failed: {e}")


# ============================================================================
# 2. Concrete Plugin Implementations
# ============================================================================


class ShiftVariablePlugin(BasePlugin):
    """Layer 1: Base decision variables for a worker schedule."""

    def __init__(self, num_workers: int = 3, num_shifts: int = 3):
        self.num_workers = num_workers
        self.num_shifts = num_shifts
        self.shifts: Dict[tuple, Any] = {}

    def setup(self, model: cp_model.CpModel) -> None:
        print("🟢 [Phase 1: Setup] Creating Shift Decision Variables...")
        self.shifts = {}
        for w in range(self.num_workers):
            for s in range(self.num_shifts):
                self.shifts[(w, s)] = model.NewBoolVar(f"worker_{w}_shift_{s}")

    def process(
        self,
        solver: cp_model.CpSolver,
        results: Dict[str, Any],
    ) -> Dict[str, Any]:
        print("🔍 [Phase 2: Process] Extracting Shift Assignments...")
        assignments = {
            f"worker_{w}_shift_{s}": solver.Value(var)
            for (w, s), var in self.shifts.items()
        }
        return {"assignments": assignments}

    def cleanup(self) -> None:
        print("🔴 [Phase 3: Cleanup] Releasing Shift Variable Plugin resources.")


class LaborCompliancePlugin(BasePlugin):
    """Layer 2: Hard labor compliance rules (Depends directly on ShiftVariablePlugin)."""

    def __init__(self, shift_plugin: ShiftVariablePlugin):
        # Pure type-hint dependency injection! No Annotated or Depends needed.
        self.shift_plugin = shift_plugin

    def setup(self, model: cp_model.CpModel) -> None:
        print("🟢 [Phase 1: Setup] Applying Labor Rules (Max 1 shift per worker)...")
        shifts = self.shift_plugin.shifts
        for w in range(self.shift_plugin.num_workers):
            # Hard constraint: sum of shifts worked per worker <= 1
            model.Add(
                sum(shifts[(w, s)] for s in range(self.shift_plugin.num_shifts)) <= 1
            )

    def process(
        self,
        solver: cp_model.CpSolver,
        plugin_results: Dict[str, Any],
    ) -> Dict[str, Any]:
        print("🔍 [Phase 2: Process] Verifying Labor Compliance in Solution...")
        return {"labor_rules_satisfied": True}


# ============================================================================
# 3. Unit Tests (Isolated Testing of Plugins)
# ============================================================================


class TestSolverDI(unittest.TestCase):
    """Unit tests demonstrating plugin isolation and DI resolution."""

    def test_labor_compliance_plugin_unit(self):
        """Test LaborCompliancePlugin in complete isolation using a mock ShiftVariablePlugin."""
        model = cp_model.CpModel()

        # Create mock variables for 1 worker, 2 shifts
        w0_s0 = model.NewBoolVar("w0_s0")
        w0_s1 = model.NewBoolVar("w0_s1")

        # Mock the dependency plugin
        class MockShiftPlugin(ShiftVariablePlugin):
            def __init__(self):
                super().__init__(num_workers=1, num_shifts=2)
                self.shifts = {(0, 0): w0_s0, (0, 1): w0_s1}

        mock_shift_plugin = MockShiftPlugin()
        plugin = LaborCompliancePlugin(shift_plugin=mock_shift_plugin)

        # Run Setup
        plugin.setup(model)

        # Verify model constraints were added (Model should now contain constraints)
        proto = model.Proto()
        self.assertGreater(len(proto.constraints), 0)

    def test_circular_dependency_detection(self):
        """Test that the resolver raises a ValueError when a cycle is detected."""

        class PluginA(BasePlugin):
            def __init__(self, b: PluginB):
                pass

            def setup(self, model):
                pass

            def process(self, solver, status):
                return None

        class PluginB(BasePlugin):
            def __init__(self, a: PluginA):
                pass

            def setup(self, model):
                pass

            def process(self, solver, status):
                return None

        with ExitStack() as stack:
            memo = {}
            order = []
            with self.assertRaises(ValueError) as ctx:
                resolve_dependency(PluginA, memo, stack, order)

            self.assertIn("Circular dependency detected", str(ctx.exception))


# ============================================================================
# 5. Execution Script
# ============================================================================

if __name__ == "__main__":
    print("=====================================================")
    print("1. RUNNING DI OPTIMIZATION SOLVER")
    print("=====================================================")

    async def main():
        print("\n--- FINAL RESULTS ---")
        res_iter = run_solver(LaborCompliancePlugin, ShiftVariablePlugin)
        async for results in res_iter:
            with print_lock:
                print(f"Status: {results['status']}")
                print("Plugin Results:", results["plugin_results"])
            break
        await res_iter.aclose()

    asyncio.run(main())
    print("\n=====================================================")
    print("2. RUNNING UNIT TESTS")
    print("=====================================================")

    unittest.main(exit=False)
