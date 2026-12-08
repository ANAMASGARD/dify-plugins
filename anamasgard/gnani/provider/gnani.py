from dify_plugin import ModelProvider

from provider.client import validate_key


class GnaniProvider(ModelProvider):
    def validate_provider_credentials(self, credentials: dict) -> None:
        validate_key(credentials)
