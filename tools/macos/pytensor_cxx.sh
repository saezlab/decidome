#!/bin/sh
# Prints the compiler PyTensor must be given on this machine, or nothing when its own choice works.
#
# On macOS, PyTensor 2.38 links with -ld64 (see tools/macos/clang++). Where clang++ compiles a program but not with
# that flag, this prints the path of the wrapper that drops it; on Linux, on older macOS toolchains and where no
# compiler is installed, it prints nothing and PyTensor is left alone. The Makefile calls it once per run.
[ "$(uname -s)" = "Darwin" ] || exit 0
[ -x /usr/bin/clang++ ] || exit 0
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d) || exit 0
trap 'rm -rf "$tmp"' EXIT
echo 'int main() { return 0; }' > "$tmp/probe.cpp"
/usr/bin/clang++ "$tmp/probe.cpp" -o "$tmp/probe" >/dev/null 2>&1 || exit 0
/usr/bin/clang++ "$tmp/probe.cpp" -ld64 -o "$tmp/probe" >/dev/null 2>&1 || echo "$here/clang++"
