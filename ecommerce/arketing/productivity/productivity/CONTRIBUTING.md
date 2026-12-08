# Contributing to AI-Business-Automation

Thanks for your interest in contributing! This project is a collection of small, practical, open-source tools that help with digital marketing, e-commerce, social media content and productivity. Contributions of all sizes are welcome: new tools, bug fixes, documentation, examples and ideas.

By contributing, you agree that your work will be released under the project's [MIT License](LICENSE).

## Ways to contribute

- **Report a bug:** open a GitHub Issue with the command you ran, what you expected, and what happened (include your Python version and operating system).
- **Suggest a feature or tool:** open an Issue describing the problem it solves and who it helps.
- **Improve the docs:** fix typos, clarify instructions, add usage examples.
- **Write code:** fix an issue, improve an existing tool, or add a new one.

Not sure where to start? Look for Issues labelled `good first issue` or `help wanted`, or pick an unchecked item from the Roadmap in the [README](README.md).

## Project layout

```
AI-Business-Automation/
├── marketing/        # Campaign planning and marketing tools
├── ecommerce/        # Product listings and store tools
├── social-media/     # Captions and content calendars
├── productivity/     # Task and project planning
├── docs/             # Guides and documentation
├── requirements.txt
├── LICENSE
└── README.md
```

Put each tool in the folder that matches its purpose. If none fits, open an Issue to discuss a new folder.

## Getting set up

1. **Fork** the repository on GitHub and clone your fork:
   ```bash
   git clone https://github.com/<your-username>/AI-Business-Automation.git
   cd AI-Business-Automation
   ```
2. **Create a branch** for your change:
   ```bash
   git checkout -b feature/short-description
   ```
3. Use **Python 3.9 or newer**. The existing tools need no third-party packages, so there is nothing to install.
4. *(Optional)* To try AI mode, set your own API key. Never commit it.
   ```bash
   export ANTHROPIC_API_KEY="your-key"
   ```

## Guidelines for tools

To keep the tools consistent and easy to use, please follow these conventions:

- **Standard library first.** Prefer no third-party dependencies. If a dependency is genuinely needed, explain why in your pull request and add it to `requirements.txt`.
- **Work offline.** Every tool should run without an API key, using built-in templates or rules. AI mode should be an optional upgrade, and the tool should fall back gracefully if the AI call fails.
- **Command-line friendly.** Use `argparse`, give every option a helpful `--help` description, and sensible defaults.
- **Clear errors.** Validate input and exit with a short, readable message instead of a stack trace.
- **Document at the top of the file.** Start each script with a docstring that explains what it does, its modes, and a couple of copy-paste usage examples.
- **Be honest about estimates.** Do not present made-up statistics or benchmarks as facts. If numbers are assumptions, say so in the output.
- **No secrets.** Never commit API keys, tokens, personal data or customer data. Use environment variables.
- **Include a sample input** (for example a small CSV) when a tool reads files, so others can try it quickly.

## Code style

- Follow [PEP 8](https://peps.python.org/pep-0008/), with lines up to about 100 characters.
- Use descriptive names and short functions with a single purpose.
- Add comments that explain *why*, not *what*.
- Keep changes focused. One pull request should do one thing.

## Testing your change

Before opening a pull request, check that:

1. The script compiles: `python -m py_compile your_script.py`
2. It runs in **offline mode** with typical input, edge cases (empty values, very large or very small numbers) and invalid input.
3. Any output formats it offers (such as `.md`, `.csv` or `.json`) are written correctly.
4. If you changed AI mode, it still falls back to offline mode when no key is set.

If you add automated tests, put them in a `tests/` folder and mention how to run them in your pull request.

## Submitting a pull request

1. Commit your changes with a clear message:
   ```bash
   git commit -m "Add email follow-up drafter"
   ```
2. Push your branch to your fork:
   ```bash
   git push origin feature/short-description
   ```
3. Open a **Pull Request** against the `main` branch and describe:
   - What the change does and why
   - How you tested it
   - Any new options, files or dependencies
4. Be ready to discuss feedback. Maintainers may ask for changes before merging.

Tip: for large changes, open an Issue first so we can agree on the approach before you spend time on code.

## Commit message tips

- Use the present tense and keep the first line under about 70 characters ("Add CSV export to planner", not "Added CSV export").
- Add detail in the body if the reason for the change is not obvious.

## Community standards

Be kind, patient and respectful. Assume good intent, give constructive feedback, and welcome people of every experience level. Harassment, discrimination and personal attacks are not acceptable. If you see behaviour that breaks these standards, please report it by opening an Issue or contacting the repository owner.

## Questions

Open a GitHub Issue with the `question` label and we'll do our best to help.

Thank you for helping make this project better!
