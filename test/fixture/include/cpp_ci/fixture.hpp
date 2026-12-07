#ifndef CPP_CI_FIXTURE_HPP
#define CPP_CI_FIXTURE_HPP

namespace cpp_ci {

inline constexpr int answer = 42;

template<class T>
struct box {
  T value;
};

// Importers can use this non-member operator only if the wrapper module
// exports it; import_test.cpp fails to compile otherwise.
template<class T, class U>
[[nodiscard]] constexpr bool operator==(box<T> const& a, box<U> const& b) noexcept
{
  return a.value == b.value;
}

namespace detail {

struct widget {
  int value = 7;
};

}  // namespace detail

// Public only through this using-declaration, since detail is not exported.
using detail::widget;

}  // namespace cpp_ci

#endif
