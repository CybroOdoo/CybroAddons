from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class StudioCustomization(models.Model):
    _name = 'studio.customization'
    _description = "Studio Change"
    _order = 'id desc'

    name = fields.Char(string="Change", required=True)
    kind = fields.Selection(
        selection=[
            ('view', "View"),
            ('field', "Field"),
            ('model', "Model"),
            ('menu', "Menu"),
            ('access', "Access Rights"),
            ('report', "Report"),
        ],
        required=True,
        default='view',
    )
    model = fields.Char(string="Model Name", index=True)
    model_id = fields.Many2one('ir.model', string="Model", compute='_compute_model_id')
    view_id = fields.Many2one('ir.ui.view', string="Studio View", index='btree_not_null', ondelete='cascade')
    view_type = fields.Char(string="View Type")
    arch_before = fields.Text(string="Architecture Before")
    arch_after = fields.Text(string="Architecture After")
    state = fields.Selection(
        selection=[('done', "Applied"), ('undone', "Undone")],
        required=True,
        default='done',
    )
    is_undoable = fields.Boolean(compute='_compute_is_undoable')
    user_id = fields.Many2one(
        'res.users', string="Changed By", required=True, readonly=True,
        default=lambda self: self.env.user, ondelete='cascade',
    )

    @api.depends('model')
    def _compute_model_id(self):
        IrModel = self.env['ir.model']
        for change in self:
            change.model_id = IrModel._get(change.model) if change.model else False

    @api.depends('kind', 'view_id')
    def _compute_is_undoable(self):
        for change in self:
            change.is_undoable = change.kind == 'view' and bool(change.view_id)

    def _apply_arch(self, arch):
        """ Write ``arch`` on the view, turning view validation failures into
        a readable error (e.g. when a referenced field was later deleted). """
        try:
            self.view_id.arch = arch
        except ValidationError as error:
            reason = str(error).strip().rsplit('\n\n', 1)[-1]
            raise UserError(self.env._(
                "This view change cannot be applied because the resulting view "
                "is no longer valid (for example, a referenced field may have "
                "been deleted).\n%s",
                reason,
            )) from error

    def _arch_references_missing_field(self, model, arch):
        """ Return True when ``arch`` directly references a field missing on ``model``. """
        if not model or not arch or model not in self.env:
            return False
        existing = self.env[model]._fields
        try:
            tree = etree.fromstring(arch)
        except etree.XMLSyntaxError:
            return False
        return any(
            name not in existing
            for name in tree.xpath('//field[not(ancestor::field)]/@name')
        )

    def action_undo(self):
        """ Undo this view change, which must be the latest applied one of its view. """
        self.ensure_one()
        self.env['studio.community.mixin']._check_studio_access()
        if not self.is_undoable or self.state != 'done':
            raise UserError(self.env._("This change cannot be undone."))
        latest = self.search([('view_id', '=', self.view_id.id), ('state', '=', 'done')], limit=1)
        if latest != self:
            raise UserError(self.env._("Undo the more recent changes of this view first."))
        self._apply_arch(self.arch_before)
        self.state = 'undone'
        return True

    def action_redo(self):
        """ Reapply this view change, which must be the oldest undone one of its view. """
        self.ensure_one()
        self.env['studio.community.mixin']._check_studio_access()
        if not self.is_undoable or self.state != 'undone':
            raise UserError(self.env._("This change cannot be reapplied."))
        oldest = self.search(
            [('view_id', '=', self.view_id.id), ('state', '=', 'undone')], order='id', limit=1,
        )
        if oldest != self:
            raise UserError(self.env._("Reapply the older changes of this view first."))
        self._apply_arch(self.arch_after)
        self.state = 'done'
        return True

    @api.model
    def get_recent_changes(self, limit=8):
        """ Return the latest changes formatted for the Studio home timeline. """
        self.env['studio.community.mixin']._check_studio_access()
        changes = self.search([], limit=limit)
        # only the latest applied change of each view can be undone
        latest_by_view = self._read_group(
            [('view_id', 'in', changes.view_id.ids), ('state', '=', 'done')], ['view_id'], ['id:max'],
        )
        undoable_ids = {change_id for _view, change_id in latest_by_view}
        return [{
            'id': change.id,
            'name': change.name,
            'kind': change.kind,
            'model': change.model,
            'model_name': change.model_id.name or change.model or '',
            'view_type': change.view_type,
            'state': change.state,
            'user': change.user_id.name,
            'date': fields.Datetime.to_string(change.create_date),
            'can_undo': (
                change.id in undoable_ids
                and not self._arch_references_missing_field(change.model, change.arch_before)
                and not self._arch_references_missing_field(change.model, change.arch_after)
            ),
        } for change in changes]
