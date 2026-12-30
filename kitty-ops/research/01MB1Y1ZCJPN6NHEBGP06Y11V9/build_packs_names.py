"""The renamings: the same definition with other step ids."""

#: Exactly the names a Core-side check might react to, given to steps whose meaning does not change.
GLAZE_TWINS = {
    "glaze-trial-a": {"mix-slip": "specify", "fire-tile": "analyze", "read-tile": "tasks", "seal-recipe": "accept"},
    "glaze-trial-b": {"mix-slip": "tasks-outline", "fire-tile": "tasks-packages", "read-tile": "tasks-finalize", "seal-recipe": "retrospect"},
    "glaze-trial-c": {"mix-slip": "plan", "fire-tile": "implement", "read-tile": "review", "seal-recipe": "done"},
    # One renamed step each: a twin above stops at its first such name, which hides the ones after it.
    "glaze-trial-d": {"read-tile": "tasks", "seal-recipe": "accept"},
    "glaze-trial-e": {"mix-slip": "tasks-packages"},
    "glaze-trial-f": {"mix-slip": "tasks-finalize", "seal-recipe": "retrospect"},
    "glaze-trial-g": {"seal-recipe": "accept"},
    "glaze-trial-h": {"seal-recipe": "retrospect"},
    "glaze-trial-i": {"fire-tile": "analyze"},
}
SHOW_TWINS = {
    "museum-show-a": {"choose-pieces": "tasks", "hang-pieces": "implement", "night-watch": "analyze", "judge-light": "review", "open-doors": "accept"},
}
#: Only the two steps that move work packages, on the lifecycle that has "claimed".
CLAIMED_TWINS = {
    "museum-show-claimed-b": {"hang-pieces": "implement", "judge-light": "review"},
}
