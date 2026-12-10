# Visibility and __all__

This repository enforces strict visibility rules. Public API must be explicit in names, not inferred by
``__all__`` or by implicit imports. The goal is to keep module boundaries clear, prevent accidental API
expansion, and make reviews and refactors safer.

## Why __all__ is forbidden

- ``__all__`` can hide public/private mistakes by re-exporting private names from a module.
- It makes static checks less reliable because visibility is no longer derived from the identifier name.
- It encourages implicit APIs that are harder to track during refactors.

Instead, public symbols must be named without a leading underscore and be used outside their package.

## Visibility rules

- Module scope: functions, classes, and constants used outside their package hierarchy are public. Otherwise, they
  must be prefixed with ``_``. An underscore-prefixed symbol may be used in production by sibling, parent, or child
  modules in the same package hierarchy, but not by an unrelated package.
- Package scope: files imported outside their package are public. Internal-only files should be prefixed
  with ``_``. A public-named symbol in an underscore-prefixed module is package-private: it may be used by another
  module in the same package, but not outside that package.
- Class scope: methods and attributes used outside the class are public, including within the same module.
  Internal-only members must be prefixed with ``_``.

## How enforcement works

- ``tests/repo_rules/test_visibility.py`` rejects any use of ``__all__``.
- The same test suite flags private symbols or package-private modules referenced outside their package hierarchy.
- Private symbols and package-private modules must have production usage inside their package hierarchy.
- Public symbols in package-private modules must be used outside their defining module. Public symbols in public
  modules must be used outside their package.

These checks ensure the public surface stays intentional and small, while private helpers remain private.
