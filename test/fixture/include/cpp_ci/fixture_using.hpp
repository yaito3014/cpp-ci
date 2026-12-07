#ifndef CPP_CI_FIXTURE_USING_HPP
#define CPP_CI_FIXTURE_USING_HPP

namespace cpp_ci {

namespace detail {

struct widget {
  int value = 7;
};

}  // namespace detail

// Public only through this using-declaration, since detail is not exported.
using detail::widget;

}  // namespace cpp_ci

#endif
