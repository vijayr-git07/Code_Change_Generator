from pathlib import Path
import re
import sys

PROJECT = Path("HVAC_STM32_Project")
DEBUG = PROJECT / "Debug"
CORE_SRC = PROJECT / "Core" / "Src"
CORE_MAKEFILE = DEBUG / "Core" / "Src" / "subdir.mk"


def replace_make_variable(lines, variable, entries):
    """Replace an existing += variable block in a generated Makefile."""

    pattern = re.compile(rf"^\s*{re.escape(variable)}\s*\+=")

    for index, line in enumerate(lines):
        if pattern.match(line):
            end = index + 1

            # Consume the complete backslash-continued block.
            while end <= len(lines) and lines[end - 1].rstrip().endswith("\\"):
                if end == len(lines):
                    break
                end += 1

            replacement = [f"{variable} += \\"]

            for item_index, entry in enumerate(entries):
                suffix = " \\" if item_index < len(entries) - 1 else ""
                replacement.append(f"{entry}{suffix}")

            lines[index:end] = replacement
            return

    raise RuntimeError(
        f"Could not find '{variable} +=' in {CORE_MAKEFILE}"
    )


def read_make_variable(path, variable):
    """Read entries from a backslash-continued Makefile variable."""

    lines = path.read_text().splitlines()

    for index, line in enumerate(lines):
        if re.match(rf"^\s*{re.escape(variable)}\s*\+=", line):
            entries = []
            current = line.split("+=", 1)[1].strip().rstrip("\\")

            if current:
                entries.append(current)

            while lines[index].rstrip().endswith("\\"):
                index += 1
                if index >= len(lines):
                    break

                value = lines[index].strip().rstrip("\\").strip()

                if value and not value.startswith("#"):
                    entries.append(value)

            return entries

    return []


def main():
    if not CORE_SRC.is_dir():
        raise RuntimeError(f"Source directory not found: {CORE_SRC}")

    if not CORE_MAKEFILE.is_file():
        raise RuntimeError(f"Makefile not found: {CORE_MAKEFILE}")

    # Discover all C source files, including files in nested directories.
    sources = sorted(
        path for path in CORE_SRC.rglob("*.c")
        if path.is_file()
    )

    if not sources:
        raise RuntimeError("No C source files found under Core/Src")

    # Generate CubeIDE-compatible paths.
    c_sources = [
        "../" + path.relative_to(PROJECT).as_posix()
        for path in sources
    ]

    objects = [
        "./" + path.relative_to(PROJECT).with_suffix(".o").as_posix()
        for path in sources
    ]

    dependencies = [
        "./" + path.relative_to(PROJECT).with_suffix(".d").as_posix()
        for path in sources
    ]

    # Update only the source/object/dependency lists.
    lines = CORE_MAKEFILE.read_text().splitlines()

    replace_make_variable(lines, "C_SRCS", c_sources)
    replace_make_variable(lines, "OBJS", objects)
    replace_make_variable(lines, "C_DEPS", dependencies)

    CORE_MAKEFILE.write_text("\n".join(lines) + "\n")

    # Collect object files from all CubeIDE subdirectory Makefiles.
    all_objects = []

    for makefile in sorted(DEBUG.rglob("subdir.mk")):
        all_objects.extend(read_make_variable(makefile, "OBJS"))

    # Remove duplicates while preserving order.
    all_objects = list(dict.fromkeys(all_objects))

    if not all_objects:
        raise RuntimeError("No object files found in subdir.mk files")

    # Generate the linker response file.
    objects_list = DEBUG / "objects.list"
    objects_list.write_text("\n".join(all_objects) + "\n")

    # Remove stale generated outputs for Core/Src.
    # This ensures deleted/renamed source files cannot leave stale objects.
    for pattern in ("*.o", "*.d", "*.su", "*.cyclo"):
        for generated_file in CORE_SRC.rglob(pattern):
            generated_file.unlink()

    print(f"Discovered C source files: {len(sources)}")
    print(f"Total object files for linking: {len(all_objects)}")
    print(f"Updated: {CORE_MAKEFILE}")
    print(f"Generated: {objects_list}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"CI build preparation failed: {error}", file=sys.stderr)
        sys.exit(1)
