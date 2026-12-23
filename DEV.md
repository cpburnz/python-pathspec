
Development Notes
=================


Python Versions
---------------

These are notes to myself for things to review before decommissioning EoL versions of Python.


### Python

**Python 3.9:**

- Becomes EoL in 2025-10.
- Cannot remove support until RHEL 9 ends full support in 2027-05-31.
- Cannot remove support until all major dependents stop supporting Python 3.9.

**Python 3.10:**

- Becomes EoL in 2026-10.

**Python 3.11:**

- Becomes EoL in 2027-10.

**Python 3.12:**

- Becomes EoL in 2028-10.

**Python 3.13:**

- Becomes EoL in 2029-10.

**Python 3.14:**

- Becomes EoL in 2030-10.

**Python 3.15:**

- Becomes EoL in 2031-10.

References:

- [Status of Python Versions](https://devguide.python.org/versions/)


### Flit

Review the *flit* versions of the Linux distributions below before raising the minimum version of *flit_core* in "pyproject.in.toml". Distributions build the package from source using their own version.

- Requires *flit_core* 3.2+ (as of 2026-12-22).
- Limiting which license files are in the wheel (`license-files`) requires 3.11+.
- Should not require 3.11+ because it would prevent Fedora EPEL 9 from switching from "setup.py" to Flit. RHEL 9 uses 3.9.0.


### Setuptools

Setuptools is only used by "setup.py" for legacy installations. Review the *setuptools* versions of the Linux distributions below before changing "setup.cfg" or `setup_requires` in "prebuild.py".

- Requires *setuptools* 40.8.0+ (as of 2026-12-22).
- Fedora EPEL 9 is the last known distribution to use "setup.py", including `setup.py test` (as of 2026-12-22). Fedora itself uses Flit.
- Cannot remove "setup.py" until Fedora EPEL 9 switches to Flit (`%pyproject_wheel`).
- Building with 84.2.1 works, but warns that `license = {text = "..."}` in "pyproject.toml" will no longer be supported after 2027-02-18. The replacement (`license = "MPL-2.0"`) requires *flit_core* 3.11+, and fails to build with 66.1.1 (Debian 12) and 68.1.2 (Ubuntu 24.04).


### Linux

Review the following Linux distributions.

**Arch Linux:**

- Goal:
	- Support current packages (rolling release).
- Uses Python 3.14 (as of 2026-12-22).
- Uses Flit 4.2.0 (as of 2026-12-22).
- Uses Setuptools 84.0.0 (as of 2026-10-01).
- Package is up-to-date (v1.1.1 from 2026-04-26; as of 2026-12-22).
- References:
	- Package: [python](https://archlinux.org/packages/core/x86_64/python/)
	- Package: [python-flit-core](https://archlinux.org/packages/extra/any/python-flit-core/)
	- Package: [python-pathspec](https://archlinux.org/packages/extra/any/python-pathspec/)
	- Package: [python-setuptools](https://archlinux.org/packages/extra/any/python-setuptools/)

**Debian:**

- Goal:
	- Support stable release.
- Debian 12 "Bookworm":
	- Previous stable release as of 2026-12-22.
	- Becomes EoL on 2028-06-30.
	- Uses Python 3.11.
	- Uses Flit 3.8.0.
	- Uses Setuptools 66.1.1.
- Debian 13 "Trixie":
	- Current stable release as of 2026-12-22.
	- Becomes EoL on 2030-06-30.
	- Uses Python 3.13.
	- Uses Flit 3.12.0.
	- Uses Setuptools 78.1.1.
- References:
	- [Debian Releases](https://wiki.debian.org/DebianReleases)
	- Package: [flit](https://packages.debian.org/stable/flit)
	- Package: [python3](https://packages.debian.org/stable/python3)
	- Package: [python3-pathspec](https://packages.debian.org/stable/python3-pathspec)
	- Package: [python3-setuptools](https://packages.debian.org/stable/python3-setuptools)

**Fedora:**

- Goal:
	- Support oldest supported release.
- Fedora 44:
	- Oldest supported release as of 2026-12-22.
	- Becomes EoL on 2027-06-02.
	- Uses Python 3.14.
	- Uses Flit 3.12.0.
	- Uses Setuptools 80.10.2.
- References:
	- [End of Life Releases
](https://docs.fedoraproject.org/en-US/releases/eol/)
	- [Fedora Linux 44 Schedule: Key
](https://fedorapeople.org/groups/schedule/f-44/f-44-key-tasks.html)
	- [Multiple Pythons](https://developer.fedoraproject.org/tech/languages/python/multiple-pythons.html)
	- Package: [python-flit-core](https://packages.fedoraproject.org/pkgs/python-flit-core/python3-flit-core/)
	- Package: [python-pathspec](https://src.fedoraproject.org/rpms/python-pathspec)
	- Package: [python-setuptools](https://packages.fedoraproject.org/pkgs/python-setuptools/python3-setuptools/)

**Gentoo:**

- Uses Python 3.11+ (as of 2025-06-26).
- Uses Flit 4.2.0 (as of 2026-12-22).
- Uses Setuptools 84.2.1 (as of 2026-12-22).
- References:
	- Package: [flit-core](https://packages.gentoo.org/packages/dev-python/flit-core)
	- Package: [pathspec](https://packages.gentoo.org/packages/dev-python/pathspec)
	- Package: [setuptools](https://packages.gentoo.org/packages/dev-python/setuptools)

**RHEL via Fedora EPEL:**

- Goal:
	- Support oldest release with recent version of *python-pathspec* package.
- RHEL 9:
	- Oldest release with recent version of *python-pathspec* package (v1.0.3 from 2026-01-09; as of 2026-12-22).
	- Ends full support on 2027-05-31.
	- Ends maintenance support on 2032-05-31. Fedora EPEL 9 becomes EoL at the same time.
	- Package is built using "setup.py" (as of 2026-12-22).
	- Uses Python 3.9.
	- Uses Flit 3.9.0.
	- Uses Setuptools 53.0.0.
- References:
	- [Chapter 1. Introduction to Python](https://access.redhat.com/documentation/en-us/red_hat_enterprise_linux/9/html/installing_and_using_dynamic_programming_languages/assembly_introduction-to-python_installing-and-using-dynamic-programming-languages#con_python-versions_assembly_introduction-to-python)
	- Package: [python-flit-core](https://access.redhat.com/errata/RHBA-2024:2530)
	- Package: [python-pathspec](https://src.fedoraproject.org/rpms/python-pathspec)
	- Package: [python-setuptools](https://access.redhat.com/errata/RHBA-2025:20517)

**Ubuntu:**

- Goal:
	- Support oldest LTS release in standard support.
- Ubuntu 22.04 "Jammy Jellyfish":
	- Active LTS release as of 2025-06-26.
	- Ends standard support in 2027-04.
	- Package is outdated (v0.9.0 from 2021-07-17; as of 2026-12-22).
	- Uses Python 3.10.
	- Uses Flit 3.6.0.
	- Uses Setuptools 59.6.0.
- Ubuntu 24.04 "Noble Numbat":
	- Active LTS release as of 2026-12-22.
	- Ends standard support in 2029-04.
	- Package is outdated (v0.12.1 from 2023-12-10; as of 2026-12-22).
	- Uses Python 3.12.
	- Uses Flit 3.9.0.
	- Uses Setuptools 68.1.2.
- Ubuntu 26.04 "Resolute Raccoon":
	- Latest LTS release as of 2026-12-22.
	- Ends standard support in 2031-04.
	- Package is recent (v1.0.4 from 2026-01-26; as of 2026-12-22).
	- Uses Python 3.14.
	- Uses Flit 3.12.0.
	- Uses Setuptools 78.1.1.
- References:
	- [Releases](https://wiki.ubuntu.com/Releases)
	- Package: [flit](https://packages.ubuntu.com/jammy/flit) (jammy)
	- Package: [flit](https://packages.ubuntu.com/noble/flit) (noble)
	- Package: [flit](https://packages.ubuntu.com/resolute/flit) (resolute)
	- Package: [python3](https://packages.ubuntu.com/jammy/python3) (jammy)
	- Package: [python3](https://packages.ubuntu.com/noble/python3) (noble)
	- Package: [python3](https://packages.ubuntu.com/resolute/python3) (resolute)
	- Package: [python3-pathspec](https://packages.ubuntu.com/jammy/python3-pathspec) (jammy)
	- Package: [python3-pathspec](https://packages.ubuntu.com/noble/python3-pathspec) (noble)
	- Package: [python3-pathspec](https://packages.ubuntu.com/resolute/python3-pathspec) (resolute)
	- Package: [python3-setuptools](https://packages.ubuntu.com/jammy/python3-setuptools) (jammy)
	- Package: [python3-setuptools](https://packages.ubuntu.com/noble/python3-setuptools) (noble)
	- Package: [python3-setuptools](https://packages.ubuntu.com/resolute/python3-setuptools) (resolute)


### PyPI

Review the following PyPI packages.

[ansible-lint](https://pypi.org/project/ansible-lint/)

- v25.9.2 (latest as of 2025-10-20) requires Python 3.10+.
- [ansible-lint on Wheelodex](https://www.wheelodex.org/projects/ansible-lint/).

[black](https://pypi.org/project/black/)

- v25.9.0 (latest as of 2025-10-20) requires Python 3.9+.
- [black on Wheelodex](https://www.wheelodex.org/projects/black/).

[dvc](https://pypi.org/project/dvc/)

- v3.63.0 (latest as of 2025-10-20) requires Python 3.9+.
- [dvc on Wheelodex](https://www.wheelodex.org/projects/dvc/).

[hatchling](https://pypi.org/project/hatchling/)

- v1.27.0 (latest as of 2025-10-20) requires Python 3.8+, but next release will require Python 3.9+.
- [hatchling on Wheelodex](https://www.wheelodex.org/projects/hatchling/).

[mypy](https://pypi.org/project/mypy/)

- v2.5.0 (latest as of 2026-12-22) requires Python 3.10+.
- Uses *pathspec* for `--exclude-gitignore` since v1.16.0.
- [mypy on Wheelodex](https://www.wheelodex.org/projects/mypy/).

[yamllint](https://pypi.org/project/yamllint/)

- v1.37.1 (latest as of 2025-10-20) requires Python 3.9+.
- [yamllint on Wheelodex](https://www.wheelodex.org/projects/yamllint/).
