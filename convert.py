"""Convert a Studio project to an editable PowerPoint without opening the GUI."""
import argparse
from pathlib import Path
from office import export_pptx, read_project


def main():
    parser = argparse.ArgumentParser(description="Studio project (.json or .json.gz) to editable .pptx")
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".pptx":
        parser.error("output must end in .pptx")
    if args.output.exists() and not args.overwrite:
        parser.error("output already exists (choose a new name or use --overwrite)")
    try:
        export_pptx(read_project(args.project), args.output)
    except (ValueError, OSError, ImportError) as error:
        parser.exit(1, f"convert: {error}\n")


if __name__ == "__main__":
    main()
