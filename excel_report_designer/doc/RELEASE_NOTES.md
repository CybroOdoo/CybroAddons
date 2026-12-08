## Module <excel_report_designer>

#### 17.11.2026
#### Version 20.0.1.0.0
#### ADD

- Initial release of Excel Report Designer.
- Create Excel reports for any model, with the fields to print selected by the user.

#### 24.11.2026
#### Version 20.0.1.0.1
##### UPDT

- Added `/** @odoo-module **/` annotation to `action_manager.js` to fix module loading error.
- Renamed report handler key in registry to `excel_report_designer_xlsx` to avoid `DuplicatedKeyError`.
- Scoped report handler to module models and added dedicated route `/excel_report_designer/xlsx_reports` to prevent conflicts when installed with other XLSX report modules.