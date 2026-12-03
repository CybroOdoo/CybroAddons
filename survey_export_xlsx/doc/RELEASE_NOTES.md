## Module <survey_export_xlsx>

#### 04.11.2026
#### Version 20.0.1.0.0
#### ADD

- Initial release of Survey XLSX Report.
- This module helps to export survey answers in XLSX format

#### 24.11.2026
#### Version 20.0.1.0.1
##### UPDT

- Renamed report handler key in registry to `survey_export_xlsx` to avoid `DuplicatedKeyError`.
- Scoped report handler to `survey.xlsx.report` and added dedicated route `/survey_export_xlsx/xlsx_reports` to prevent conflicts when installed with other XLSX report modules.