# Run by cmake-test.yml's package-test job; fails unless the job keeps its
# contract with the script.

cmake_minimum_required(VERSION 3.23)

foreach(
    variable
    CPP_CI_PACKAGE_TEST_DIR
    CPP_CI_PACKAGE_TEST_CMAKE_ARGS
    CPP_CI_FIXTURE_CMAKE_VERSIONS
    CPP_CI_FIXTURE_CXX
)
    if(NOT DEFINED ${variable})
        message(FATAL_ERROR "${variable} is not set")
    endif()
endforeach()

if(NOT CMAKE_VERSION IN_LIST CPP_CI_FIXTURE_CMAKE_VERSIONS)
    message(
        FATAL_ERROR
        "ran with CMake ${CMAKE_VERSION}, expected one of ${CPP_CI_FIXTURE_CMAKE_VERSIONS}"
    )
endif()

if(
    NOT "-DCMAKE_CXX_COMPILER=${CPP_CI_FIXTURE_CXX}"
        IN_LIST CPP_CI_PACKAGE_TEST_CMAKE_ARGS
)
    message(
        FATAL_ERROR
        "got the arguments ${CPP_CI_PACKAGE_TEST_CMAKE_ARGS}, expected the compiler ${CPP_CI_FIXTURE_CXX}"
    )
endif()

if(NOT IS_DIRECTORY "${CPP_CI_PACKAGE_TEST_DIR}")
    message(FATAL_ERROR "${CPP_CI_PACKAGE_TEST_DIR} is not a directory")
endif()
file(
    GLOB entries
    LIST_DIRECTORIES true
    "${CPP_CI_PACKAGE_TEST_DIR}/*"
    "${CPP_CI_PACKAGE_TEST_DIR}/.*"
)
if(entries)
    message(FATAL_ERROR "${CPP_CI_PACKAGE_TEST_DIR} is not empty: ${entries}")
endif()

# The arguments must configure a project that builds a named module.
set(binary_dir "${CPP_CI_PACKAGE_TEST_DIR}/build")
execute_process(
    COMMAND
        "${CMAKE_COMMAND}" -S "${CMAKE_CURRENT_LIST_DIR}" -B "${binary_dir}"
        ${CPP_CI_PACKAGE_TEST_CMAKE_ARGS} -DCMAKE_CXX_STANDARD=20
        -DCPP_CI_FIXTURE_MODULE=ON
    COMMAND_ERROR_IS_FATAL ANY
)
execute_process(
    COMMAND "${CMAKE_COMMAND}" --build "${binary_dir}"
    COMMAND_ERROR_IS_FATAL ANY
)
get_filename_component(cmake_bin_dir "${CMAKE_COMMAND}" DIRECTORY)
execute_process(
    COMMAND
        "${cmake_bin_dir}/ctest" --test-dir "${binary_dir}" --output-on-failure
        --no-tests=error
    COMMAND_ERROR_IS_FATAL ANY
)
