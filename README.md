# cpp-ci

Shared GitHub Actions CI for C++ libraries built with CMake.

- `setup-cxx`: composite action that installs GCC or Clang (Ubuntu) or selects
  an MSVC toolset by version prefix (Windows, via
  [yaito3014/setup-msvc](https://github.com/yaito3014/setup-msvc)), plus Ninja.
- `.github/workflows/cmake-test.yml`: reusable workflow that builds and tests a
  CMake project with Ninja over C++ versions x Debug/Release x
  {GCC 14, Clang 21, Clang 21 + libc++, MSVC 14.44, MSVC 14.5x} (the GCC and
  Clang versions are the defaults of inputs), caches
  `build/_deps`, and posts the warning table with
  [cpp-warning-notifier](https://github.com/iris-cpp/cpp-warning-notifier).

## Reusable workflow

```yaml
name: Test

permissions:
  contents: read
  id-token: write

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  test:
    uses: yaito3014/cpp-ci/.github/workflows/cmake-test.yml@v0.4.4
    with:
      cxx-versions: "[11, 14, 17, 20, 23, 26]"
      cmake-args: -DMY_PROJECT_CI=ON
```

| Input | Default | |
|---|---|---|
| `cxx-versions` | (required) | JSON array of C++ versions |
| `cmake-args` | `""` | Extra configure arguments, separated by whitespace (newlines included) and passed without quoting or expansion |
| `module-cmake-args` | `""` | Like `cmake-args`, but only for the C++20 and later jobs |
| `module-gen-args` | `""` | Arguments to `tools/gen_module.py`; checks that the generated module is up to date |
| `gen-module-ref` | the release's tag | cpp-ci ref to take `tools/gen_module.py` from |
| `package-test` | `""` | CMake script, relative to `source-dir`, that tests the installed package; see below |
| `package-test-args` | `""` | Extra arguments to `cmake` before `-P package-test`, split like `cmake-args` |
| `package-cmake-versions` | `["3.28.4", "4.3.4", "4.5.1"]` | JSON array of the CMake versions (from PyPI) that run `package-test` |
| `package-compiler` | `clang` | Compiler that runs `package-test`: `gcc` or `clang`, in the version given by `gcc-version` or `clang-version` |
| `source-dir` | `.` | Directory containing the top-level `CMakeLists.txt` |
| `notify` | `true` | Run cpp-warning-notifier |
| `gcc` | `true` | Run the GCC jobs |
| `clang` | `true` | Run the Clang jobs with libstdc++ |
| `clang-libcxx` | `true` | Run the Clang jobs with libc++ |
| `msvc` | `true` | Run the MSVC jobs |
| `gcc-version` | `"14"` | GCC major version of the GCC jobs |
| `clang-version` | `"21"` | Clang major version of both kinds of Clang jobs |
| `ubuntu-version` | `"24.04"` | Ubuntu version of the runner of the GCC, Clang and package-test jobs; it decides which compiler versions can be installed |

MSVC jobs start at C++14. On Visual Studio 2022 the C++23 job uses
`/std:c++latest` and the matrix skips C++26. On Visual Studio 2026 with
MSVC 19.52.37029 or newer, CMake selects `/std:c++23` for C++23 and
`/std:c++latest` for C++26. The latter job installs CMake 4.5.2 if the
runner has an older version and requires the requested language mode.

Tests run with `ctest --test-dir build`.

The `build/_deps` cache is keyed by the job's configuration and a hash of every
`CMakeLists.txt` and everything in `cmake/` under `source-dir`, so declare
dependencies there: a change to them saves a new cache, starting from the
previous one.

A library that offers a C++20 named module next to its headers can pass the
option that builds it, e.g. `module-cmake-args: -DMY_PROJECT_MODULE=ON`, so the
module and its tests are built in the same jobs as the header tests. This
repository's own test workflow builds a named module this way with every
compiler in the matrix.

`tools/gen_module.py` generates such a module from the headers: it includes
them in the global module fragment and exports their public names with
using-declarations. It is a uv script; run it with Clang on `PATH` (or named by
`--clang` or `CLANG`) from the same cpp-ci release as the workflow:

```sh
uv run --script https://raw.githubusercontent.com/yaito3014/cpp-ci/v0.4.4/tools/gen_module.py \
  --module my.project --namespace my::project --include-dir include \
  --output modules/my.project.cppm my/project.hpp
```

With the same arguments (relative to `source-dir`) as `module-gen-args`, the
workflow runs it with `--check` on Ubuntu with Clang 21 and fails if the
committed module differs from the generated one.

A name that the headers make public with a namespace-scope using-declaration
(e.g. `using detail::thing;`) is exported too, but GCC 14, which the matrix
uses, cannot import a module that exports such a name ("failed to read compiled
module: Bad file data"); GCC 15 can.

`package-test` names a CMake script that installs the project and builds
consumer projects against it with `find_package`. One job per entry of
`package-cmake-versions` runs it on Ubuntu with `package-compiler` (Clang 21
by default) and Ninja:

```sh
cmake -DCPP_CI_PACKAGE_TEST_DIR=<empty scratch directory> \
  "-DCPP_CI_PACKAGE_TEST_CMAKE_ARGS=-G;Ninja;-DCMAKE_CXX_COMPILER=<compiler>" \
  <package-test-args> -P <package-test>
```

The script passes `CPP_CI_PACKAGE_TEST_CMAKE_ARGS` to every configure step it
runs. The default versions cover a CMake that reads only config packages
(3.28, also the first with C++20 modules), the first that reads CPS packages
(4.3), and the latest.

`id-token: write` is required even with `notify: false`, because GitHub checks
the nested job's permissions before evaluating its `if`.

## setup-cxx

```yaml
- id: setup
  uses: yaito3014/cpp-ci/setup-cxx@v0.4.4
  with:
    compiler: gcc        # gcc | clang | msvc
    version: 14          # gcc/clang major version
    # toolset-prefix: "14.44"   # msvc
- run: cmake -G Ninja -DCMAKE_CXX_COMPILER=${{ steps.setup.outputs.cxx }} -B build .
```

Outputs: `cxx` (compiler executable) and `msvc-toolset` (full toolset version,
msvc only).

## Releasing

`cmake-test.yml` pins `setup-cxx` by tag and defaults `gen-module-ref` to a
tag, so a release bumps those references, and the ones in this README, to the
new tag in the same commit that gets tagged. The `setup-cxx` job in this
repository's own test workflow tests the action at the current commit.
