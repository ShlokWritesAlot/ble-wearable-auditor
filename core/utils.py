# Utility functions for Project Phantom-Flick

def ensure_directories_exist(directories: list[str]) -> None:
    """Ensure that a list of directories exist."""
    import os
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
