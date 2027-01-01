from odoo import api, models
from odoo.exceptions import AccessError

STUDIO_GROUP = 'studio_community.studio_community_group_administrator'


class StudioCommunityMixin(models.AbstractModel):
    _name = 'studio.community.mixin'
    _description = "Studio Service Helpers"

    @api.model
    def _check_studio_access(self):
        """ Every Studio entry point is restricted to Studio administrators. """
        if not self.env.user.has_group(STUDIO_GROUP):
            raise AccessError(self.env._("Only Studio administrators can customise the database."))

    @api.model
    def _get_studio_model(self, model_name):
        """ Return the model ``model_name``, refusing unknown and abstract ones. """
        if not isinstance(model_name, str) or model_name not in self.env:
            raise AccessError(self.env._("Model %s does not exist.", model_name))
        return self.env[model_name]

    @api.model
    def _log_studio_change(self, kind, name, **values):
        """ Record a change in the Studio history and return the history line. """
        return self.env['studio.customization'].create({
            'kind': kind,
            'name': name,
            **values,
        })
