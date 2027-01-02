## Summary

<!-- Briefly describe what this pull request changes and why. -->

## Changes

- 

## Verification

- [ ] `python -m py_compile bot.py config.py generate_cert.py && python -m compileall cogs/ services/ tests/ -q` passes
- [ ] `python -m unittest discover -s tests -v` passes
- [ ] `cd dash-ui && npm run lint && npm run build` passes *(if dashboard changed)*
- [ ] Localization files (`locales/en.json`, `locales/hu.json`) updated *(if user-facing strings changed)*

## Screenshots (if applicable)

<!-- Drag and drop before/after screenshots here. -->
