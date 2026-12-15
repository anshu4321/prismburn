.PHONY: all test
all: bin/libholodisx.dylib
	PATH="$$HOME/.cargo/bin:$$PATH" cargo build --locked --release --manifest-path vendor/rayink/core/Cargo.toml --lib --bin rayink-core

bin/libholodisx.dylib: native/mac.c
	mkdir -p bin
	clang -O2 -Wall -Wextra -dynamiclib -framework CoreFoundation -framework IOKit $< -o $@

test:
	.venv/bin/python -m pytest tests -q
