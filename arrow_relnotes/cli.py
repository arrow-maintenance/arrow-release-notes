#!/usr/bin/env python3
"""CLI tool for fetching Apache Arrow release notes from GitHub."""

import os
import sys
import argparse
import json
from datetime import date, timedelta
import requests
import pandas as pd

# Optional import for AI organization
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


def validate_token(gh_token):
    """Validate GitHub token by making a test API call."""
    try:
        resp = requests.get(
            "https://api.github.com/user",
            headers={
                "Accept": "application/vnd.github.v3+json",
                "Authorization": f"token {gh_token}",
            },
            timeout=10,
        )

        if resp.status_code == 401:
            print("Error: Invalid GitHub token", file=sys.stderr)
            return False
        elif resp.status_code != 200:
            print(f"Warning: Token validation returned status {resp.status_code}", file=sys.stderr)

        return True
    except requests.RequestException as e:
        print(f"Warning: Could not validate token: {e}", file=sys.stderr)
        return True  # Continue anyway


def check_rate_limit(headers, verbose=False):
    """Check GitHub API rate limit and warn if low."""
    if 'X-RateLimit-Remaining' in headers:
        remaining = int(headers['X-RateLimit-Remaining'])
        limit = int(headers.get('X-RateLimit-Limit', 5000))

        if verbose:
            print(f"API rate limit: {remaining}/{limit} remaining")
        elif remaining < 100:
            print(f"Warning: Only {remaining} API requests remaining", file=sys.stderr)


def get_data(gh_token, last_date, verbose=False, quiet=False):
    """Fetch all issues from Apache Arrow GitHub repo since last_date."""
    http_headers = {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"token {gh_token}",
    }

    data = []
    page_number = 1

    while True:
        try:
            resp = requests.get(
                "https://api.github.com/repos/apache/arrow/issues",
                params={
                    "state": "all",
                    "since": last_date,
                    "per_page": 100,
                    "page": page_number,
                },
                headers=http_headers,
                timeout=30,
            )

            resp.raise_for_status()

        except requests.Timeout:
            print("Error: Request timed out", file=sys.stderr)
            sys.exit(1)
        except requests.HTTPError as e:
            print(f"Error: GitHub API returned status {resp.status_code}", file=sys.stderr)
            print(f"Response: {resp.text}", file=sys.stderr)
            sys.exit(1)
        except requests.RequestException as e:
            print(f"Error: Network request failed: {e}", file=sys.stderr)
            sys.exit(1)

        # Check rate limit
        check_rate_limit(resp.headers, verbose=verbose)

        try:
            json_data = resp.json()
        except json.JSONDecodeError as e:
            print(f"Error: Failed to parse JSON response: {e}", file=sys.stderr)
            sys.exit(1)

        for item in json_data:
            data.append(item)

        if verbose:
            print(f"Fetched page {page_number} ({len(json_data)} items)")

        # Search through all pages from the REST API
        if "Link" in resp.headers and 'rel="next"' in resp.headers["Link"]:
            page_number += 1
        else:
            break

    return data


def select_subset_of_issue_items(issue):
    """Extract relevant fields from an issue."""
    new_list = {}

    list_of_info = [
        "html_url",
        "title",
        "state",
        "milestone",
        "comments",
        "created_at",
        "author_association",
    ]

    for info in list_of_info:
        new_list[info] = issue.get(info)

    new_list["labels"] = [i["name"] for i in issue.get("labels", [])]

    return new_list


def get_all(data, component):
    """Filter issues by component label."""
    issues = []
    prs = []

    for item in data:
        for label in item.get("labels", []):
            if label.get("name") == "Component: " + component:
                if "pull_request" in item:
                    prs.append(select_subset_of_issue_items(item))
                else:
                    issues.append(select_subset_of_issue_items(item))
                break

    return pd.DataFrame(issues), pd.DataFrame(prs)


def organize_issues(release_issues, api_key, milestone, verbose=False):
    """Organize issues by category using Claude API and return formatted markdown."""
    if not verbose:
        print("Organizing issues with Claude AI...")

    client = anthropic.Anthropic(api_key=api_key)

    # Build list of issues for batch categorization
    issues_list = []
    for idx, row in release_issues.iterrows():
        issues_list.append(f"{idx}. {row['title']}")

    issues_text = "\n".join(issues_list)

    prompt = f"""You are analyzing GitHub issues from Apache Arrow for release notes. Categorize each issue into ONE category.

Categories:
- compatibility: Breaking changes, deprecations, dropped support (e.g., "Drop Python 3.9", "changed to be a class method")
- feature: New features, new capabilities, new APIs (e.g., "Add utility function", "Expose CSV writer option")
- improvement: Enhancements, optimizations, upgrades to existing features (e.g., "Require Cython 3.1", "support for pandas attrs")
- bugfix: Bug fixes, crash fixes, incorrect behavior fixes (e.g., "seg faults", "fails compiling", "Schema not hashable")
- other: CI, packaging, documentation, tests (e.g., "[CI]", "[Packaging]", "[Docs]", "wheels", "verify-rc")

Issues to categorize:
{issues_text}

Respond with ONLY a JSON object mapping issue numbers to categories. Example format:
{{"0": "feature", "1": "bugfix", "2": "other"}}"""

    try:
        message = client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=2000,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        # Parse response
        response_text = message.content[0].text.strip()

        # Extract JSON from response (might be wrapped in markdown code blocks)
        if "```json" in response_text:
            response_text = response_text.split("```json")[1].split("```")[0].strip()
        elif "```" in response_text:
            response_text = response_text.split("```")[1].split("```")[0].strip()

        categorization = json.loads(response_text)

        if verbose:
            print(f"Categorized {len(categorization)} issues")

    except Exception as e:
        error_msg = str(e)
        print(f"Error during categorization: {error_msg}", file=sys.stderr)

        # Provide helpful hints for common errors
        if "credit balance is too low" in error_msg.lower():
            print("Hint: Add credits at https://console.anthropic.com/settings/billing", file=sys.stderr)
            print("New accounts get $5 in free credits after adding a payment method.", file=sys.stderr)
        elif "invalid authentication" in error_msg.lower() or "401" in error_msg:
            print("Hint: Check your ANTHROPIC_API_KEY environment variable", file=sys.stderr)

        print("Falling back to 'other' category for all issues", file=sys.stderr)
        categorization = {}

    # Initialize categories
    categories = {
        'compatibility': [],
        'feature': [],
        'improvement': [],
        'bugfix': [],
        'other': []
    }

    # Organize issues by category
    for idx, row in release_issues.iterrows():
        category = categorization.get(str(idx), 'other').lower()

        # Normalize category names
        if category not in categories:
            category = 'other'

        if verbose:
            print(f"  [{category}] {row['title'][:60]}...")

        categories[category].append(row)

    # Build markdown output
    markdown = f"# Release {milestone}\n\n"

    # Section mapping
    sections = {
        'compatibility': 'Compatibility notes',
        'feature': 'New features',
        'improvement': 'Other improvements',
        'bugfix': 'Relevant bug fixes',
        'other': 'Other'
    }

    for category_key, section_title in sections.items():
        issues = categories[category_key]
        if issues:
            markdown += f"## {section_title}\n\n"
            for issue in issues:
                markdown += f"* {issue['title']} [{issue['issue']}]({issue['html_url']})\n"
            markdown += "\n"

    return markdown


def save_output(release_issues, output_file, output_format):
    """Save release issues to file in specified format."""
    if output_format == 'json':
        release_issues.to_json(output_file, orient='records', indent=2)
    elif output_format == 'csv':
        release_issues.to_csv(output_file, index=False)
    elif output_format == 'tsv':
        release_issues.to_csv(output_file, sep='\t', index=False)
    else:
        raise ValueError(f"Unknown format: {output_format}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Fetch Apache Arrow release notes for a specific component and milestone'
    )
    parser.add_argument('component', help='Component name (e.g., Python, C++)')
    parser.add_argument('milestone', help='Milestone version (e.g., 22.0.0)')
    parser.add_argument(
        '--days',
        type=int,
        default=120,
        help='Number of days to look back (default: 120)'
    )
    parser.add_argument(
        '--output',
        default=None,
        help='Output filename (default: release_<milestone>.{format})'
    )
    parser.add_argument(
        '--format',
        choices=['csv', 'tsv', 'json'],
        default='tsv',
        help='Output format (default: tsv)'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Verbose output'
    )
    parser.add_argument(
        '-q', '--quiet',
        action='store_true',
        help='Quiet mode (minimal output)'
    )
    parser.add_argument(
        '--organize',
        action='store_true',
        help='Organize issues by category using Claude AI (requires ANTHROPIC_API_KEY and anthropic package)'
    )

    args = parser.parse_args()

    # Validate flags
    if args.verbose and args.quiet:
        print("Error: Cannot use both --verbose and --quiet", file=sys.stderr)
        sys.exit(1)

    # Validate organize flag
    if args.organize:
        if not ANTHROPIC_AVAILABLE:
            print("Error: --organize requires the anthropic package. Install with: pip install arrow-relnotes[ai]",
                  file=sys.stderr)
            sys.exit(1)

        anthropic_key = os.environ.get('ANTHROPIC_API_KEY')
        if not anthropic_key:
            print("Error: --organize requires ANTHROPIC_API_KEY environment variable",
                  file=sys.stderr)
            sys.exit(1)

        if args.format != 'tsv':
            print("Warning: --organize will output markdown format, ignoring --format flag", file=sys.stderr)

    # Get GitHub token from environment variable
    gh_token = os.environ.get('GH_API_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if not gh_token:
        print("Error: GitHub token not found. Set GH_API_TOKEN or GITHUB_TOKEN environment variable",
              file=sys.stderr)
        sys.exit(1)

    # Validate token
    if args.verbose:
        print("Validating GitHub token...")
    if not validate_token(gh_token):
        sys.exit(1)

    # Calculate date range
    last = date.today() - timedelta(days=args.days)
    last_date = last.strftime("%Y-%m-%dT%H:%M:%SZ")

    if not args.quiet:
        print(f"Fetching {args.component} issues for milestone {args.milestone}...")
        print(f"Looking back {args.days} days (since {last.strftime('%Y-%m-%d')})")

    # Fetch data
    data = get_data(gh_token, last_date, verbose=args.verbose, quiet=args.quiet)

    if not args.quiet:
        print(f"Fetched {len(data)} total issues/PRs")

    # Filter by component
    issues_df, prs_df = get_all(data, args.component)

    if not args.quiet:
        print(f"Found {len(issues_df)} issues with Component: {args.component}")

    if len(issues_df) == 0:
        print("No issues found with that component. Exiting.")
        sys.exit(0)

    # Filter by milestone - use copy to avoid SettingWithCopyWarning
    issues_df = issues_df.dropna(subset=['milestone'])
    release_issues = issues_df[issues_df.state == 'closed'].copy()

    if len(release_issues) == 0:
        print("No closed issues found. Exiting.")
        sys.exit(0)

    release_issues = release_issues[['title', 'html_url', 'milestone']]

    # Extract issue number properly (handle variable length issue numbers)
    release_issues['issue'] = "GH-" + release_issues.html_url.str.split('/').str[-1]

    # Extract milestone title with proper error handling
    release_issues['milestone2'] = release_issues.milestone.apply(
        lambda x: x.get('title') if isinstance(x, dict) else None
    )

    # Filter by milestone
    release_issues = release_issues[release_issues.milestone2 == args.milestone]

    if len(release_issues) == 0:
        print(f"No closed issues found for milestone {args.milestone}. Exiting.")
        sys.exit(0)

    # Clean up columns
    release_issues = release_issues.drop(columns=['milestone', 'milestone2'])
    release_issues = release_issues[['title', 'issue', 'html_url']]

    if not args.quiet:
        print(f"Found {len(release_issues)} closed issues for milestone {args.milestone}")

    # Organize with Claude if requested
    if args.organize:
        # Get Anthropic API key (already validated above)
        anthropic_key = os.environ.get('ANTHROPIC_API_KEY')

        # Organize issues
        markdown = organize_issues(release_issues, anthropic_key, args.milestone, verbose=args.verbose)

        # Determine output filename
        if args.output:
            output_file = args.output
        else:
            output_file = f"release_{args.milestone.replace('.', '_')}.md"

        # Save markdown
        with open(output_file, 'w') as f:
            f.write(markdown)

        if not args.quiet:
            print(f"\nSaved organized release notes to {output_file}")

    else:
        # Show preview
        if not args.quiet:
            print("\nPreview (first 5 issues):")
            print(release_issues.head().to_string(index=False))
            print()

        # Determine output filename
        if args.output:
            output_file = args.output
        else:
            extension = args.format
            output_file = f"release_{args.milestone.replace('.', '_')}.{extension}"

        # Save to file
        save_output(release_issues, output_file, args.format)

        if not args.quiet:
            print(f"Saved {len(release_issues)} issues to {output_file}")


if __name__ == '__main__':
    main()
