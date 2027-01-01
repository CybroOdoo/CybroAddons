from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval

OPERATION_ORDER = 'crud'


class StudioAccessManager(models.AbstractModel):
    _name = 'studio.access.manager'
    _inherit = ['studio.community.mixin']
    _description = "Studio Access Manager"

    @api.model
    def get_access(self, model):
        """ Return the access records of ``model``: permissions per group and
        restrictions applying to everybody. """
        self._check_studio_access()
        ir_model = self._get_ir_model(model)
        accesses = self.env['ir.access'].with_context(active_test=False).search(
            [('model_id', '=', ir_model.id)], order='group_id, id',
        )
        return {
            'model': model,
            'model_name': ir_model.name,
            'accesses': [{
                'id': access.id,
                'name': access.name,
                'group_id': access.group_id.id,
                'group_name': access.group_id.full_name or '',
                'operation': access.operation,
                'domain': access.domain or '',
                'active': access.active,
                'is_standard': access.is_standard,
            } for access in accesses],
        }

    @api.model
    def save_access(self, model, values):
        """ Create or update an access record of ``model`` and return its id. """
        self._check_studio_access()
        ir_model = self._get_ir_model(model)
        Access = self.env['ir.access'].with_context(active_test=False)
        vals = {}
        if 'operation' in values:
            vals['operation'] = self._normalize_operation(values['operation'])
        if 'domain' in values:
            vals['domain'] = self._check_domain(values['domain'])
        if 'active' in values:
            vals['active'] = bool(values['active'])
        if 'name' in values and values['name']:
            vals['name'] = values['name']
        if values.get('id'):
            access = Access.browse(values['id']).exists()
            if not access or access.model_id != ir_model:
                raise UserError(self.env._("This access record does not exist anymore."))
            access.write(vals)
        else:
            group = self.env['res.groups'].browse(values.get('group_id')).exists()
            vals.setdefault('operation', 'r')
            vals.setdefault('name', f"{model} {group.name or 'restriction'}")
            access = Access.create({**vals, 'model_id': ir_model.id, 'group_id': group.id})
        self._log_studio_change(
            'access', self.env._("Access rights of %s updated", ir_model.name), model=model,
        )
        return access.id

    @api.model
    def delete_access(self, model, access_id):
        self._check_studio_access()
        ir_model = self._get_ir_model(model)
        access = self.env['ir.access'].with_context(active_test=False).browse(access_id).exists()
        if not access or access.model_id != ir_model:
            raise UserError(self.env._("This access record does not exist anymore."))
        if access.is_standard:
            raise UserError(self.env._(
                "This access is defined by an app: deactivate it instead of deleting it.",
            ))
        access.unlink()
        self._log_studio_change(
            'access', self.env._("Access rights of %s updated", ir_model.name), model=model,
        )
        return True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _get_ir_model(self, model):
        self._get_studio_model(model)
        return self.env['ir.model']._get(model)

    @api.model
    def _normalize_operation(self, operation):
        """ Return ``operation`` as the ordered subset of ``crud`` it denotes. """
        letters = set(operation or '')
        if not letters or not letters <= set(OPERATION_ORDER):
            raise UserError(self.env._("An access must allow at least one operation."))
        return ''.join(letter for letter in OPERATION_ORDER if letter in letters)

    @api.model
    def _check_domain(self, domain):
        domain = (domain or '').strip()
        if not domain or domain == '[]':
            return False
        try:
            # same evaluation context as the access records: user and companies
            safe_eval(domain, {'user': self.env.user, 'company_ids': [], 'company_id': False, 'uid': self.env.uid})
        except (ValueError, SyntaxError, NameError, TypeError, AttributeError) as error:
            raise UserError(self.env._("Invalid domain: %s", error)) from error
        return domain
