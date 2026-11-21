export abstract class TemplateRenderer {
    abstract render(template: string, values: object): string;
}

export class MustacheRenderer extends TemplateRenderer {
    render(template: string, values: object): string { return template; }
}
