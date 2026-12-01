import test_agent as prior


class PreviewAgentCliTests(prior.AgentCliTests):
    def run_cli(self, *args, **kwargs):
        kwargs.setdefault("condition", "preview")
        return super().run_cli(*args, **kwargs)
