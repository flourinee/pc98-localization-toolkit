# SPDX-License-Identifier: GPL-2.0-only
cmake_minimum_required(VERSION 3.25)
project(pc98_native LANGUAGES CXX)
include(CTest)
include(CheckCXXSourceCompiles)
option(PC98_BINDINGS "Build CPython extension" ON)
option(PC98_REQUIRE_REFLECTION "Reject any fallback when validating annotated tuple bindings" OFF)
if(MSVC)
  set(dialect /std:c++latest)
else()
  set(dialect -std=c++26)
endif()
set(CMAKE_REQUIRED_FLAGS "${dialect}")
check_cxx_source_compiles("
  #include <span>
  #if __cplusplus <= 202302L && (!defined(_MSVC_LANG) || _MSVC_LANG <= 202302L)
  #error C++26 required
  #endif
  int main() { return std::span<const int>{}.size(); }" PC98_HAS_CXX26)
if(NOT PC98_HAS_CXX26)
  message(FATAL_ERROR "${CMAKE_CXX_COMPILER} ${CMAKE_CXX_COMPILER_VERSION} needs C++26 mode and std::span")
endif()
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
  string(APPEND CMAKE_REQUIRED_FLAGS " -freflection")
endif()
check_cxx_source_compiles("
  #include <meta>
  struct Op { int field; };
  int main() {
    Op op{1};
    template for (constexpr auto m : std::define_static_array(
        std::meta::nonstatic_data_members_of(^^Op, std::meta::access_context::current())))
      return op.[:m:] - 1;
  }" PC98_REFLECTION)
if(PC98_REQUIRE_REFLECTION AND (NOT PC98_REFLECTION OR NOT PC98_BINDINGS))
  message(FATAL_ERROR "Reflection validation requires <meta>, template for and CPython bindings")
endif()
add_library(pc98_core STATIC core.cpp binary.cpp lzss.cpp graphics.cpp pcm.cpp bitmap.cpp disc.cpp qnt.cpp vsp.cpp pms.cpp)
set_target_properties(pc98_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_compile_options(pc98_core PUBLIC "${dialect}")
if(BUILD_TESTING)
  add_executable(core_test test.cpp)
  target_link_libraries(core_test PRIVATE pc98_core)
  add_test(NAME core COMMAND core_test)
endif()
if(PC98_BINDINGS)
  find_package(Python 3.11 REQUIRED COMPONENTS Interpreter Development.Module)
  find_package(pybind11 CONFIG REQUIRED)
  pybind11_add_module(_pc98_native MODULE NO_EXTRAS bindings.cpp)
  target_link_libraries(_pc98_native PRIVATE pc98_core)
  if(PC98_REFLECTION)
    target_compile_definitions(_pc98_native PRIVATE PC98_REFLECTION=1)
    if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
      target_compile_options(_pc98_native PRIVATE -freflection)
    endif()
    if(BUILD_TESTING)
      add_test(NAME reflected_engines COMMAND Python::Interpreter -I -B
               "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/reflection_vectors.py" "$<TARGET_FILE_DIR:_pc98_native>")
      add_test(NAME reflected_parameters COMMAND Python::Interpreter -I -B -c [=[
import sys
import unittest
sys.path.insert(0, sys.argv[1])
import _pc98_native as module
assert module.LZSS_FIELDS == ("n", "max", "min", "r0", "bias", "mode", "fill", "msb", "high")
assert module.RELOCATION_FIELDS == ("offset", "width", "value", "is_signed", "big_endian")
# This target can be run independently of a full flat skill deployment.
case = unittest.TestCase()
for invoke, row in (
    (lambda r: module.lzss_compress(b"A", r), (4096, 18, 3, 4078, 1, 2, 0, False, False)),
    (lambda r: module.relocate_fields(b"A", (r,)), (0, 1, -1, True, False))):
    case.assertTrue(invoke(row))
    case.assertRaises(ValueError, invoke, row[:-1])
    case.assertRaises(ValueError, invoke, (*row, 1))
    for slot in range(len(row)):
        case.assertRaises((TypeError, RuntimeError, ValueError), invoke, (*row[:slot], object(), *row[slot + 1:]))
]=] "$<TARGET_FILE_DIR:_pc98_native>")
    endif()
  endif()
  if(MINGW)
    target_compile_options(_pc98_native PRIVATE -Wa,-mbig-obj)
    target_link_options(_pc98_native PRIVATE -static)
  endif()
  file(GENERATE OUTPUT "${CMAKE_BINARY_DIR}/extension.txt"
       CONTENT "$<TARGET_FILE:_pc98_native>\n${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}\n$<BOOL:${PC98_REFLECTION}>\n")
endif()
