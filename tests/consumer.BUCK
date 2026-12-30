[
    cxx_test(
        name = "consumer-" + style,
        srcs = ["consumer.cc"],
        link_style = style,
        deps = [
            "abseil//:btree",
            "abseil//:flat_hash_map",
            "abseil//:statusor",
            "abseil//:str_format",
            "abseil//:strings",
            "re2//:re2",
        ],
    )
    for style in ["static", "shared"]
]
