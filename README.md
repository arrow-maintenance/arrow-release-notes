# arrow-relnotes

CLI tool for fetching Apache Arrow release notes from GitHub.

## Installation

### Using uv (recommended - faster)

```bash
# Install uv if you haven't already
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create virtual environment and install in development mode
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv pip install -e .

# To enable AI organization features (optional)
uv pip install -e ".[ai]"
```

### Using pip

```bash
# Install in development mode
pip install -e .

# Or install directly
pip install .

# To enable AI organization features (optional)
pip install -e ".[ai]"
```

## Setup

Set your GitHub API token as an environment variable:

```bash
export GH_API_TOKEN="your_github_token_here"
# or
export GITHUB_TOKEN="your_github_token_here"
```

The tool will validate your token before fetching data.

### Optional: AI Organization

To use the `--organize` flag for automatic categorization of issues, you also need:

```bash
export ANTHROPIC_API_KEY="your_anthropic_api_key_here"
```

Get your API key from [Anthropic Console](https://console.anthropic.com/).

**Cost:** The API is pay-as-you-go (not a subscription). Organizing ~35 issues costs approximately **$0.01-0.02 per run** using Claude 3.5 Sonnet. New accounts get $5 in free credits. Monitor usage at [Anthropic Usage](https://console.anthropic.com/settings/usage).

## Usage

```bash
arrow-relnotes <component> <milestone> [options]
```

### Examples

```bash
# Fetch Python component issues for milestone 22.0.0 (default TSV format)
arrow-relnotes Python 22.0.0

# Fetch C++ component issues for milestone 21.0.0
arrow-relnotes C++ 21.0.0

# Look back 90 days instead of default 120
arrow-relnotes Python 22.0.0 --days 90

# Specify custom output file
arrow-relnotes Python 22.0.0 --output my_release_notes.txt

# Output in JSON format
arrow-relnotes Python 22.0.0 --format json

# Output in CSV format
arrow-relnotes Python 22.0.0 --format csv

# Verbose mode (shows API rate limits and page fetching)
arrow-relnotes Python 22.0.0 --verbose

# Quiet mode (minimal output, useful for scripts)
arrow-relnotes Python 22.0.0 --quiet

# AI-organized release notes (requires anthropic package and ANTHROPIC_API_KEY)
arrow-relnotes Python 22.0.0 --organize

# Combine with verbose to see categorization in action
arrow-relnotes Python 22.0.0 --organize --verbose
```

### Options

- `--days N` - Number of days to look back (default: 120)
- `--output FILE` - Output filename (default: `release_<milestone>.{format}`)
- `--format {csv,tsv,json}` - Output format (default: tsv)
- `-v, --verbose` - Verbose output (shows API rate limits, page fetching)
- `-q, --quiet` - Quiet mode (minimal output)
- `--organize` - Organize issues by category using Claude AI (requires `anthropic` package and `ANTHROPIC_API_KEY`)

## Output

### Standard Output

The tool generates a file with columns:
- **title** - Issue title
- **issue** - Issue number (GH-XXXXX)
- **html_url** - GitHub URL

#### Output Formats

**TSV (default)** - Tab-separated values with header:
```tsv
title	issue	html_url
[Python] Free-threaded musllinux...	GH-47625	https://github.com/apache/arrow/issues/47625
[Python] Schema not hashable...	GH-47602	https://github.com/apache/arrow/issues/47602
```

**CSV** - Comma-separated values with header:
```csv
title,issue,html_url
"[Python] Free-threaded musllinux...",GH-47625,https://github.com/apache/arrow/issues/47625
```

**JSON** - Array of objects:
```json
[
  {
    "title": "[Python] Free-threaded musllinux...",
    "issue": "GH-47625",
    "html_url": "https://github.com/apache/arrow/issues/47625"
  }
]
```

### Organized Output (with `--organize`)

When using the `--organize` flag, Claude AI categorizes each issue and outputs a structured markdown file:

```markdown
# Release 22.0.0

## Compatibility notes

* [Python][Packaging] Drop Python 3.9 support [GH-47443](https://github.com/apache/arrow/issues/47443)
* [Python] `FileSystem.from_uri` changed to be a... [GH-47179](https://github.com/apache/arrow/issues/47179)

## New features

* [Python] Expose CSV writer option `quoting_header` [GH-47575](https://github.com/apache/arrow/issues/47575)
* [Python] Add a utility function to create Arrow... [GH-47172](https://github.com/apache/arrow/issues/47172)

## Other improvements

* [Python] Require Cython 3.1 [GH-47370](https://github.com/apache/arrow/issues/47370)
* [Python] Add support for pandas DataFrame.attrs [GH-45382](https://github.com/apache/arrow/issues/45382)

## Relevant bug fixes

* [Python] Schema not hashable when metadata is set [GH-47602](https://github.com/apache/arrow/issues/47602)
* [Python] FileFragment.open() seg faults on fil... [GH-47301](https://github.com/apache/arrow/issues/47301)

## Other

* [CI][Python] Migrate AppVeyor job to GitHub ac... [GH-42137](https://github.com/apache/arrow/issues/42137)
* [Python][CI] vcpkg dependencies fail rebuilding [GH-47367](https://github.com/apache/arrow/issues/47367)
```

Claude uses the issue title to automatically categorize into:
- **Compatibility notes** - Breaking changes, deprecations
- **New features** - New capabilities
- **Other improvements** - Enhancements to existing features
- **Relevant bug fixes** - Bug fixes
- **Other** - CI, documentation, and other changes

## Features

- **Token Validation** - Validates GitHub token before fetching data
- **Error Handling** - Robust error handling for network issues, timeouts, and API errors
- **Rate Limit Monitoring** - Warns when API rate limit is low
- **Flexible Output** - Supports CSV, TSV, and JSON formats
- **Preview** - Shows first 5 issues before saving
- **Proper Issue Extraction** - Handles issue numbers of any length (4, 5, 6+ digits)
- **AI Organization** - Optional Claude AI integration to automatically categorize and organize issues into structured release notes
