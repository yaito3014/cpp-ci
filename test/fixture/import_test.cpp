import cpp_ci.fixture;

static_assert(cpp_ci::answer == 42);
static_assert(cpp_ci::widget{}.value == 7);

int main()
{
  cpp_ci::box<int> const a{1};
  cpp_ci::box<long> const b{1};
  return a == b ? 0 : 1;
}
