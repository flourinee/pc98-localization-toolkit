# SPDX-License-Identifier: GPL-2.0-only
cmake_minimum_required(VERSION 3.25)
project(pc98_native LANGUAGES CXX)
include(CTest)
include(CheckCXXSourceCompiles)
option(PC98_BINDINGS "Build CPython extension" ON)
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
add_library(pc98_core STATIC core.cpp binary.cpp lzss.cpp graphics.cpp pcm.cpp bitmap.cpp)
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
  endif()
  if(MINGW)
    target_compile_options(_pc98_native PRIVATE -Wa,-mbig-obj)
    target_link_options(_pc98_native PRIVATE -static)
  endif()
  file(GENERATE OUTPUT "${CMAKE_BINARY_DIR}/extension.txt"
       CONTENT "$<TARGET_FILE:_pc98_native>\n${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}\n$<BOOL:${PC98_REFLECTION}>\n")
endif()
