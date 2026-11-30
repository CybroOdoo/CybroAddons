## Module <statement_report>

#### 04.08.2026
#### Version 19.0.1.0.0
#### ADD

- Initial release of Customer/ Supplier Payment Statement Report.
- This module is designed to generate  Customer/Supplier Payment
    Statement Reports.

#### 24.11.2026
#### Version 19.0.1.0.1
#### UPDT
- Fixed registry conflict for the xlsx report action handler by using a unique key ('statement_report_xlsx').
- Added multi-route support (['/statement_report/xlsx_report', '/xlsx_report']) and kwargs handling in the controller.
- Updated download URL and improved UI blocking with env.services.ui.block()/unblock().

