"""Administrator selections for fictional sources in the loopback preview."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Sample:
    provider: str
    title: str
    content: str
    keywords: frozenset[str]
    provider_ids: tuple[str, ...]
    project_only: bool = False
    updated_at: str | None = None


_PLAN = frozenset({'pine', 'launch', 'plan', 'draft', 'update', 'steps'})
HANDBOOK = Sample(
    'uploads',
    'Launch handbook',
    'Complete the accessibility review before release.',
    _PLAN | {'accessibility', 'handbook', 'review'},
    (),
)
SAMPLES = {
    'schedule': Sample(
        'drive',
        'Pine launch schedule',
        'The launch rehearsal is Tuesday at 10 a.m.',
        _PLAN | {'calendar', 'rehearsal', 'schedule', 'tuesday'},
        ('SyntheticPineFolder',),
        updated_at='2026-11-16',
    ),
    'coordination': Sample(
        'slack',
        '#pine-launch',
        'The release lead will post the rehearsal result in #pine-launch.',
        _PLAN | {'coordination', 'lead', 'rehearsal', 'slack'},
        ('TSAMPLE', 'CPINELAUNCH'),
        updated_at='2026-11-15',
    ),
    'original-decision': Sample(
        'slack',
        'Pine rehearsal timing decision',
        'We moved the Pine launch rehearsal from Friday to Tuesday to finish the accessibility review. '
        'Use the Pine launch schedule for the current time.',
        _PLAN | {'decision', 'rehearsal', 'friday', 'tuesday', 'accessibility'},
        ('TSAMPLE', 'CPINEARCHIVE'),
        updated_at='2025-09-12',
    ),
    'readiness': Sample(
        'slack',
        'Project readiness note',
        'Use the fictional codeword LANTERN BLUE for the go/no-go drill.',
        frozenset({'codeword', 'drill', 'lantern'}),
        ('TSAMPLE', 'CREADINESS'),
        project_only=True,
        updated_at='2026-10-26',
    ),
    'runbook': Sample(
        'notion',
        'Pine launch runbook',
        'Record the rehearsal result and the go/no-go decision in the runbook.',
        _PLAN | {'decision', 'notion', 'rehearsal', 'runbook'},
        ('11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222'),
        updated_at='2026-11-17',
    ),
}


class PreviewSources:
    """Back sample source management with the same scoped store as the trusted adapters."""

    def __init__(self, memberships):
        self._memberships = memberships
        self._lists = {
            'drive': (memberships.drive_folders, ('folder_id',)),
            'slack': (memberships.slack_channels, ('workspace_id', 'channel_id')),
            'notion': (memberships.notion_pages, ('workspace_id', 'page_id')),
        }
        self._add = {
            'drive': memberships.add_drive_folder,
            'slack': memberships.add_slack_channel,
            'notion': memberships.add_notion_page,
        }
        self._remove = {
            'drive': memberships.remove_drive_folder,
            'slack': memberships.remove_slack_channel,
            'notion': memberships.remove_notion_page,
        }

    def _selections(self, bearer, organization_id, provider, *, administer=False):
        list_sources, fields = self._lists[provider]
        member, rows = list_sources(bearer, organization_id, administer=administer)
        return member, {tuple(row[field] for field in fields): row for row in rows}

    def list_preview_sources(self, bearer, organization_id):
        catalog = []
        for provider in self._lists:
            _, selections = self._selections(bearer, organization_id, provider, administer=True)
            for key, sample in SAMPLES.items():
                if sample.provider == provider:
                    selection = selections.get(sample.provider_ids)
                    catalog.append(
                        {
                            'key': key,
                            'provider': provider,
                            'title': sample.title,
                            'project_only': sample.project_only,
                            'selection_id': selection['id'] if selection else None,
                            'project_id': selection['project_id'] if selection else None,
                        }
                    )
        return catalog

    def add_preview_source(self, bearer, organization_id, sample_key, project_id):
        sample = self._sample(sample_key)
        if sample.project_only and project_id is None:
            raise ValueError('Choose a project for this sample source.')
        self._add[sample.provider](bearer, organization_id, *sample.provider_ids, project_id=project_id)

    def remove_preview_source(self, bearer, organization_id, sample_key, selection_id):
        sample = self._require_selection(bearer, organization_id, sample_key, selection_id)
        if not self._remove[sample.provider](bearer, organization_id, selection_id):
            raise ValueError('The sample source selection changed.')

    def set_preview_source_access(
        self, bearer, organization_id, sample_key, selection_id, expected_project_id, project_id
    ):
        sample = self._require_selection(bearer, organization_id, sample_key, selection_id)
        if sample.project_only and project_id is None:
            raise ValueError('Choose a project for this sample source.')
        self._memberships.set_source_project(
            bearer,
            organization_id,
            sample.provider,
            selection_id,
            expected_project_id=expected_project_id,
            project_id=project_id,
        )

    def _require_selection(self, bearer, organization_id, sample_key, selection_id):
        sample = self._sample(sample_key)
        _, selections = self._selections(bearer, organization_id, sample.provider, administer=True)
        selection = selections.get(sample.provider_ids)
        if selection is None or selection['id'] != selection_id:
            raise ValueError('The sample source selection changed.')
        return sample

    def visible(self, bearer, organization_id, provider):
        if provider == 'uploads':
            return self._memberships.membership(bearer, organization_id)['id'], {'handbook': HANDBOOK}
        member, selections = self._selections(bearer, organization_id, provider)
        return member, {
            selections[sample.provider_ids]['id']: sample
            for sample in SAMPLES.values()
            if sample.provider == provider and sample.provider_ids in selections
        }

    @staticmethod
    def _sample(key):
        if not isinstance(key, str) or key not in SAMPLES:
            raise ValueError('Invalid sample source.')
        return SAMPLES[key]
