"""Stage 4 Intelligent Debugging Engine."""
from debugger.fix_generator import analyze_and_propose
from debugger.regression_checker import apply_approved_fix, list_debug_history

__all__ = ["analyze_and_propose", "apply_approved_fix", "list_debug_history"]
