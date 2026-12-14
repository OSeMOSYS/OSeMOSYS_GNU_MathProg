# OSeMOSYS GNU MathProg

Thanks for using OSeMOSYS and welcome to the OSeMOSYS community.

To run OSeMOSYS, enter the following line into your command prompt and
data file name:

    glpsol -m osemosys.txt -d  ../Training_Case_Studies/utopia.txt -o results.csv

Alternatively, install GUSEK (http://gusek.sourceforge.net/gusek.html)
and run the model within this integrated development environment (IDE).
To do so, open the datafile (e.g. `utopia.txt`) and
select "Use External .dat file" from the Options menu.
Then change to the model file and select the "Go" icon or press F5.

## Developers - Testing

This repository uses GitHub Actions to run regression tests and
harmonisation tests across the OSeMOSYS GNU MathProg long, short and fast
implementations.

Each push to a branch, and each pull request, runs the tests on Python 3.10,
3.11, 3.12 and 3.13 with GLPK 5.0 (see `.github/workflows/python.yaml`). The
results are shown in the **Checks** section of the pull request and in the
[Actions tab](https://github.com/OSeMOSYS/OSeMOSYS_GNU_MathProg/actions).

The tests must pass before a pull request may be merged into the main
repository.

Tests are defined using the Python package `pytest` and are stored in the
`tests` folder. Each test runs an OSeMOSYS model file on a test data file and
checks that the output matches a given value.

### Running the tests

To run the tests on your local computer, you need Python 3.10 or newer and
GLPK (which provides `glpsol`). The easiest way to install both is with
[conda](https://docs.conda.io/en/latest/miniconda.html):

    conda create -n osemosys -c conda-forge python=3.12 glpk pandas pytest
    conda activate osemosys
    pytest

On Ubuntu you can instead install GLPK with `sudo apt-get install glpk-utils`
and then `pip install pandas pytest`.

## Developers - Creating a new release and deploying to GitHub Releases

Creating a new release for OSeMOSYS GNU MathProg is as simple as creating a new semver
compliant tag and pushing it to GitHub. The **Release** workflow
(`.github/workflows/release.yaml`) then runs the tests and, if they pass, builds the
package using the `makefile` found in the root of the repository. The package includes
the model files from `src`, the `scripts` folder, the `simplicity.txt` test data, the
licence and an HTML render of `src/README.md`. The workflow uploads the zip to GitHub
Releases and uses this version's section of `docs/changelog.md` as the release description.

### 1. Update the changelog

Add a new heading in `docs/changelog.md` of the form `## Version 1.2.0 (YYYY-MM-DD)`,
using the version number you will tag, and describe the changes since the last release.
The workflow finds the release notes by this heading.

It can be useful to view the log of git commits since the previous release using the
following command:

    git log <yourlasttag>..HEAD

### 2. Run the tests locally

Follow the instructions above to run the tests.

### 3. Create a new tag and push to GitHub

Create a new annotated tag and push it:

    git tag -a v1.2.0 -m "A descriptive message for the release"
    git push origin v1.2.0

Please follow the Semantic Versioning [guidelines](https://semver.org/).
Tags containing a hyphen are published as pre-releases:

    git tag -a v1.2.0-alpha.1 -m "An alpha release"
    git tag -a v1.2.0-beta.1 -m "A beta release"
    git tag -a v1.2.0 -m "A stable release"

### 4. Check that the package is deployed successfully

Follow the **Release** run in the
[Actions tab](https://github.com/OSeMOSYS/OSeMOSYS_GNU_MathProg/actions/workflows/release.yaml).
Then check that the release and its zip file appear on the
[GitHub Releases page](https://github.com/OSeMOSYS/OSeMOSYS_GNU_MathProg/releases).

To rebuild the zip for an existing tag, open the Release workflow in the Actions tab,
choose **Run workflow** and enter the tag.
