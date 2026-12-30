#include <absl/container/btree_map.h>
#include <absl/container/flat_hash_map.h>
#include <absl/status/statusor.h>
#include <absl/strings/escaping.h>
#include <absl/strings/str_cat.h>
#include <absl/strings/str_format.h>
#include <re2/re2.h>

int main() {
    absl::flat_hash_map<int, int> factors = {{6, 7}};
    absl::btree_map<int, int> products = {{6, 6 * factors.at(6)}};
    absl::StatusOr<int> answer = products.at(6);
    if (!answer.ok() || absl::Base64Escape("abc") != "YWJj") return 1;
    RE2 pattern("answer=([0-9]+)");
    int result = 0;
    const auto text = absl::StrCat("answer=", absl::StrFormat("%d", *answer));
    return !RE2::FullMatch(text, pattern, &result) || result != 42;
}
