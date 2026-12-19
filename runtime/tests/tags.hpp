// The tags of the tests' objects, whose deaths they log (refmodel RefObject.tag): beside the objects, since an Instance has no
// room for what only tests ask of it. -1: no tag. A tag goes when its object dies (untag, the heap's on_death), for another
// object may have the address next
#pragma once
#include <cstdint>
#include <unordered_map>

#include "bella/object.hpp"

namespace bella {
inline std::unordered_map<const Object*, std::int64_t>& object_tags() {
    static std::unordered_map<const Object*, std::int64_t> tags;
    return tags;
}
inline std::int64_t& tag_of(const Object* o) { return object_tags().try_emplace(o, -1).first->second; }
inline void untag(const Object* o) { object_tags().erase(o); }
}  // namespace bella
