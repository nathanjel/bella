// The pre-index search from call.cpp (RL-1084), compiled separately from the runtime.
#include "bella/runtime.hpp"
#include <algorithm>
#include <cassert>
#include <set>
#include <unordered_map>

namespace {
#include "cpython_names.inc"

struct ScopeHash {
    using is_transparent = void;
    std::size_t operator()(std::string_view s) const noexcept { return std::hash<std::string_view>{}(s); }
};
std::span<const CPythonName> scope_entries(std::string_view scope) {
    static std::unordered_map<std::string, std::span<const CPythonName>, ScopeHash, std::equal_to<>> found;
    if (auto it = found.find(scope); it != found.end()) return it->second;
    // a key against "scope:": the scope's characters, then the colon
    auto before = [&](const CPythonName& e) {
        std::string_view head = e.key.substr(0, scope.size());
        if (head != scope) return head < scope;
        return e.key.size() == scope.size() || static_cast<unsigned char>(e.key[scope.size()]) < ':';
    };
    auto starts = [&](const CPythonName& e) { return e.key.size() > scope.size() && e.key.starts_with(scope) && e.key[scope.size()] == ':'; };
    const CPythonName* first = std::partition_point(std::begin(CPYTHON_NAMES), std::end(CPYTHON_NAMES), before);
    const CPythonName* last = std::partition_point(first, std::end(CPYTHON_NAMES), starts);
    return found.emplace(std::string(scope), std::span<const CPythonName>(first, last)).first->second;
}
const CPythonName* reference(std::string_view scope, std::string_view name) {
    std::span<const CPythonName> run = scope_entries(scope);
    std::size_t skip = scope.size() + 1;
    auto it = std::lower_bound(run.begin(), run.end(), name, [&](const CPythonName& e, std::string_view n) { return e.key.substr(skip) < n; });
    return it != run.end() && it->key.substr(skip) == name ? &*it : nullptr;
}

}  // namespace

int main() {
    // The two public views of cpython_find. type_text passes the table key verbatim and returns
    // the row's kind, including the distinction between an empty kind and a missing row.
    bella::ClassObject c;
    c.name = "visible";
    auto check = [&](std::string_view scope, std::string_view name) {
        const CPythonName* expected = reference(scope, name);
        c.table_key = name;
        assert(bella::cpython_has(scope, name) == (expected != nullptr));
        auto text = bella::cpython_type_text(scope, &c);
        if (expected) assert(text && *text == expected->kind);
        else assert(!text);
    };

    std::set<std::string_view> scopes{""}, names{"", ":", "absent", "é"};
    for (const auto& entry : CPYTHON_NAMES) {
        auto split = entry.key.find(':');
        auto scope = entry.key.substr(0, split);
        auto name = entry.key.substr(split + 1);
        scopes.insert(scope);
        names.insert(name);
        assert(reference(scope, name) == &entry);
        for (std::size_t i = 0; i < name.size(); ++i) {
            std::string changed(name);
            changed[i] ^= 1;
            check(scope, changed);
        }
        check(scope, std::string(name) + '\0');
        check(std::string(scope) + ':', name);
        check(std::string(scope) + '\0', name);
        for (std::size_t i = 1; i < scope.size(); ++i) check(scope.substr(0, i), name);
    }
    // Includes every hit and every cross-scope miss, including names shared by a scope and its prefix.
    for (auto scope : scopes)
        for (auto name : names) check(scope, name);
    check("object", std::string(10000, 'a'));
    check(std::string(10000, 'a'), "__doc__");
}
