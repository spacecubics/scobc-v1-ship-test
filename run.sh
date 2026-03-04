#!/bin/sh

DATE="$(date +%Y%m%d_%H%M%S)"

cd "$(dirname "$0")" || exit 1

ALL="$(find tests -name "*.sh" | sed -e 's/\.sh$//' -e 's|^tests/||' | sort | xargs)"

if [ "$#" -eq 0 ]; then
    tests="$ALL"
else
    tests="$(echo "$@" | xargs -n1 | sort | uniq | xargs)"
fi

echo "Test started at $DATE: $(echo "$tests" | xargs)"

for test in $tests; do
    if [ ! -f "tests/${test}.sh" ]; then
        echo "Test not found: ${test}"
        continue
    fi

    "tests/${test}.sh"
done
