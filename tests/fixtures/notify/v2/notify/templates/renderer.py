from abc import ABC, abstractmethod


class TemplateRenderer(ABC):
    @abstractmethod
    def render(self, template: str, values: dict) -> str:
        ...


class MustacheRenderer(TemplateRenderer):
    def render(self, template: str, values: dict) -> str:
        return template.format(**values)
