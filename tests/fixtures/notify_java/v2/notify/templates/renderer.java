package notify.templates;
abstract class TemplateRenderer { abstract String render(String template, Object values); }
class MustacheRenderer extends TemplateRenderer { String render(String template, Object values) { return template; } }
