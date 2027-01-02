cmake_minimum_required(VERSION 3.30)
project(asm_toolchain VERSION 1.0.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(asm_core STATIC
        src/Assembler.cpp
        src/Directives.cpp
        src/ImageWriter.cpp
        src/InstrEncoding.cpp
        src/Linker.cpp
        src/Parser.cpp
        src/Pass1.cpp
        src/Pass2.cpp
        src/RelocResolver.cpp
        src/SectionMerger.cpp
        src/Serializer.cpp
        src/SymbolTable.cpp
)
target_include_directories(asm_core PUBLIC include)

add_executable(cpua src/asm_cli.cpp)
target_link_libraries(cpua PRIVATE asm_core)

add_executable(cpul src/ld_cli.cpp)
target_link_libraries(cpul PRIVATE asm_core)

add_executable(cpu_objdump src/cpu_objdump.cpp)
target_include_directories(cpu_objdump PRIVATE include)

add_executable(test_symbol_table EXCLUDE_FROM_ALL tests/test_symbol_table.cpp)
target_link_libraries(test_symbol_table PRIVATE asm_core)

add_executable(test_symbol_bindings EXCLUDE_FROM_ALL tests/test_symbol_bindings.cpp)
target_link_libraries(test_symbol_bindings PRIVATE asm_core)

set_target_properties(cpua cpul cpu_objdump
        PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
)

include(GNUInstallDirs)
install(TARGETS cpua cpul cpu_objdump
        RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)

install(FILES include/RegisterDependent.hpp include/InstrEncoding.hpp
        DESTINATION ${CMAKE_INSTALL_INCLUDEDIR}/cpu816/asm
)

set(CPACK_PACKAGE_NAME "asm_toolchain")
set(CPACK_PACKAGE_VENDOR "CPU816 Project Authors")
set(CPACK_PACKAGE_VERSION "${PROJECT_VERSION}")
set(CPACK_GENERATOR "TGZ;ZIP")

include(CPack)

message(STATUS "Configuring asm_toolchain ${PROJECT_VERSION}")
message(STATUS "Build binaries will be placed in: ${CMAKE_BINARY_DIR}/bin")
message(STATUS "Install prefix: ${CMAKE_INSTALL_PREFIX} (override with: cmake --install build --prefix <dir>)")
