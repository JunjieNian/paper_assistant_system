# Contributing

Thank you for your interest in Paper Assistant System! We welcome contributions of all kinds.

## How to Contribute

1. **Fork** the repository
2. **Create a branch** (`git checkout -b feature/your-feature`)
3. **Make changes** — follow the code conventions below
4. **Commit** (`git commit -m "feat: add your feature"`)
5. **Push** (`git push origin feature/your-feature`)
6. **Open a Pull Request**

## Reporting Bugs

Open an issue with:
- Clear description of the bug
- Steps to reproduce
- Expected vs actual behavior
- Environment info (OS, Python version, Node.js version, browser)

## Code Conventions

### Python (backend)
- Follow PEP 8
- Use type annotations
- Format with `black .` and check with `flake8 .`

### JavaScript/React (frontend)
- Use ESLint (`npm run lint`)
- Components: PascalCase, functions: camelCase

## Commit Messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add new feature
fix: fix a bug
docs: update documentation
refactor: code refactoring
test: add or update tests
chore: build/tooling changes
```

## Pull Request Checklist

- [ ] Code follows project conventions
- [ ] All tests pass
- [ ] Related documentation updated
- [ ] Commit messages follow the convention
- [ ] No merge conflicts
