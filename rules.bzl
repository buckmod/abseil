"""Build one source tree per configuration, with tests only in this workspace."""

def _googletest():
    native.http_archive(
        name = "googletest",
        urls = ["https://codeload.github.com/google/googletest/tar.gz/v1.18.0"],
        sha256 = "6e3191c1455468b3fc35a417fb565c1c5071aee1b7e7f85e30cf48a98d37d8b5",
        strip_prefix = "googletest-1.18.0",
        sub_targets = {
            "includes": ["googletest/include", "googlemock/include"],
            "roots": ["googletest", "googlemock"],
            "gtest": ["googletest/src/gtest-all.cc"],
            "gtest_main": ["googletest/src/gtest_main.cc"],
            "gmock": ["googlemock/src/gmock-all.cc"],
            "gmock_main": ["googlemock/src/gmock_main.cc"],
        },
    )
    for name in ["includes", "roots"]:
        native.prebuilt_cxx_library(
            name = "google_" + name,
            header_only = True,
            header_dirs = [":googletest[{}]".format(name)],
        )
    for name, dep in [
        ("gtest", "google_includes"),
        ("gtest_main", "gtest"),
        ("gmock", "gtest"),
        ("gmock_main", "gmock"),
    ]:
        native.cxx_library(
            name = name,
            srcs = [":googletest[{}]".format(name)],
            deps = [":google_roots"],
            exported_deps = [":" + dep],
        )

def _randen_flags(name):
    # Let Randen detect CPU features at runtime. Only the hardware implementation
    # and its direct test need the architecture-specific instructions.
    if name not in ["random_internal_randen_hwaes_impl", "random_internal_randen_hwaes_test"]:
        return []
    return select({
        "prelude//cpu:x86_64": ["-maes", "-msse4.1"],
        "prelude//cpu:arm64": ["-march=armv8-a+crypto"],
        "DEFAULT": [],
    })

def abseil(libraries, public, helpers, tests):
    root = get_cell_name() == get_root_cell_name()
    if root:
        _googletest()
        libraries = libraries | helpers
    else:
        tests = {}
    native.http_archive(
        name = "source",
        urls = ["https://codeload.github.com/abseil/abseil-cpp/tar.gz/20260817.0"],
        sha256 = "f7e05179df39c45434cad433f5783840bb3788ef322976f9138bc6b72b3a107d",
        strip_prefix = "abseil-cpp-20260817.0",
        sub_targets = {name: srcs for name, (srcs, _) in (libraries | tests).items() if srcs},
    )
    native.prebuilt_cxx_library(
        name = "headers",
        header_only = True,
        header_dirs = [":source"],
    )
    for name, (srcs, deps) in libraries.items():
        native.cxx_library(
            name = name,
            srcs = [":source[{}]".format(name)] if srcs else [],
            exported_deps = [":headers"] + [":" + dep for dep in deps],
            compiler_flags = _randen_flags(name),
            exported_linker_flags = ["-lrt"] if name == "base" else [],
            visibility = ["PUBLIC"] if name in public else [],
        )
    for name, (_srcs, deps) in tests.items():
        native.cxx_test(
            name = name,
            srcs = [":source[{}]".format(name)],
            deps = [":headers"] + [":" + dep for dep in deps],
            # The B-tree stress tests insert millions of keys. Optimize this
            # test translation unit while keeping debug assertions enabled.
            compiler_flags = ["-O1"] if name == "btree_test" else _randen_flags(name),
            preprocessor_flags = [
                "-DABSL_DEFINE_UNQUALIFIED_STATUS_TESTING_MACROS",
            ] if name == "status_matchers_with_unqualified_macros_test" else [],
        )
