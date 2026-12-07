cmake_minimum_required(VERSION 3.23)

project(cpp_ci_fixture LANGUAGES CXX)

enable_testing()

add_executable(cpp_ci_fixture main.cpp)

# Lower bounds of the __cplusplus (or _MSVC_LANG) value for each standard; the
# bounds for 23 and 26 accept the provisional values compilers report.
set(CPP_CI_MIN_11 201103L)
set(CPP_CI_MIN_14 201402L)
set(CPP_CI_MIN_17 201703L)
set(CPP_CI_MIN_20 202002L)
set(CPP_CI_MIN_23 202003L)
set(CPP_CI_MIN_26 202303L)
if(DEFINED CMAKE_CXX_STANDARD)
    target_compile_definitions(
        cpp_ci_fixture
        PRIVATE CPP_CI_MIN_CPLUSPLUS=${CPP_CI_MIN_${CMAKE_CXX_STANDARD}}
    )
endif()

if(CMAKE_CXX_FLAGS MATCHES "-stdlib=libc\\+\\+")
    target_compile_definitions(cpp_ci_fixture PRIVATE CPP_CI_EXPECT_LIBCXX)
endif()

add_test(NAME cpp_ci_fixture COMMAND cpp_ci_fixture)

option(CPP_CI_FIXTURE_MODULE "build and test the cpp_ci.fixture named module" OFF)
option(
    CPP_CI_FIXTURE_EXPECT_MODULE
    "fail unless CPP_CI_FIXTURE_MODULE is set in the C++20 and later jobs"
    OFF
)
if(
    CPP_CI_FIXTURE_EXPECT_MODULE
    AND CMAKE_CXX_STANDARD GREATER_EQUAL 20
    AND NOT CPP_CI_FIXTURE_MODULE
)
    message(FATAL_ERROR "module-cmake-args missed a C++${CMAKE_CXX_STANDARD} job")
endif()
if(CPP_CI_FIXTURE_MODULE)
    # cmake-test.yml passes module-cmake-args only to the C++20 and later jobs.
    if(CMAKE_CXX_STANDARD LESS 20)
        message(FATAL_ERROR "module-cmake-args reached a C++${CMAKE_CXX_STANDARD} job")
    endif()
    if(CMAKE_VERSION VERSION_LESS 3.28)
        message(FATAL_ERROR "CPP_CI_FIXTURE_MODULE needs CMake 3.28 or newer")
    endif()

    add_library(cpp_ci_fixture_headers INTERFACE)
    target_include_directories(cpp_ci_fixture_headers INTERFACE include)

    add_library(cpp_ci_fixture_module STATIC)
    target_sources(
        cpp_ci_fixture_module
        PUBLIC
            FILE_SET CXX_MODULES
                BASE_DIRS modules
                FILES modules/cpp_ci.fixture.cppm
    )
    target_link_libraries(cpp_ci_fixture_module PUBLIC cpp_ci_fixture_headers)
    target_compile_features(cpp_ci_fixture_module PUBLIC cxx_std_20)

    add_executable(cpp_ci_fixture_import import_test.cpp)
    # Scanning is off by default under the 3.23 policies (CMP0155).
    set_target_properties(cpp_ci_fixture_import PROPERTIES CXX_SCAN_FOR_MODULES ON)
    target_link_libraries(cpp_ci_fixture_import PRIVATE cpp_ci_fixture_module)
    add_test(NAME cpp_ci_fixture_import COMMAND cpp_ci_fixture_import)

    # A separate module, because GCC 14 cannot import one that exports a name
    # the headers declare with a namespace-scope using-declaration ("failed to
    # read compiled module: Bad file data"); GCC 15 can.
    if(
        NOT (
            CMAKE_CXX_COMPILER_ID STREQUAL "GNU"
            AND CMAKE_CXX_COMPILER_VERSION VERSION_LESS 15
        )
    )
        add_library(cpp_ci_fixture_using_module STATIC)
        target_sources(
            cpp_ci_fixture_using_module
            PUBLIC
                FILE_SET CXX_MODULES
                    BASE_DIRS modules
                    FILES modules/cpp_ci.fixture_using.cppm
        )
        target_link_libraries(
            cpp_ci_fixture_using_module
            PUBLIC cpp_ci_fixture_headers
        )
        target_compile_features(cpp_ci_fixture_using_module PUBLIC cxx_std_20)

        add_executable(cpp_ci_fixture_import_using import_using_test.cpp)
        set_target_properties(
            cpp_ci_fixture_import_using
            PROPERTIES CXX_SCAN_FOR_MODULES ON
        )
        target_link_libraries(
            cpp_ci_fixture_import_using
            PRIVATE cpp_ci_fixture_using_module
        )
        add_test(
            NAME cpp_ci_fixture_import_using
            COMMAND cpp_ci_fixture_import_using
        )
    endif()
endif()
