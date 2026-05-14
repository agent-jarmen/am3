import { useEffect, useRef } from "react";
import type { JSX } from "react";
import {
  BlockTypeSelect,
  BoldItalicUnderlineToggles,
  CodeToggle,
  CreateLink,
  DiffSourceToggleWrapper,
  InsertTable,
  InsertThematicBreak,
  ListsToggle,
  MDXEditor,
  type MDXEditorMethods,
  Separator,
  UndoRedo,
  codeBlockPlugin,
  diffSourcePlugin,
  headingsPlugin,
  linkDialogPlugin,
  linkPlugin,
  listsPlugin,
  markdownShortcutPlugin,
  quotePlugin,
  tablePlugin,
  thematicBreakPlugin,
  toolbarPlugin,
} from "@mdxeditor/editor";
import "@mdxeditor/editor/style.css";

type MarkdownNoteEditorProps = {
  markdown: string;
  onChange: (markdown: string) => void;
  autoFocus?: boolean;
  className?: string;
};

/**
 * Rich Markdown editor used by workspace notes.
 *
 * The workspace backend stores notes as plain Markdown files in a local,
 * git-backed vault. This component intentionally accepts and emits only a
 * Markdown string so the editor remains a view over that canonical file format
 * rather than a second document model.
 */
export function MarkdownNoteEditor({
  markdown,
  onChange,
  autoFocus = false,
  className = "",
}: MarkdownNoteEditorProps): JSX.Element {
  const editorRef = useRef<MDXEditorMethods>(null);

  useEffect(() => {
    if (editorRef.current && editorRef.current.getMarkdown() !== markdown) {
      editorRef.current.setMarkdown(markdown);
    }
  }, [markdown]);

  return (
    <MDXEditor
      ref={editorRef}
      className={`workspace-markdown-editor ${className}`}
      contentEditableClassName="workspace-markdown-editor-content"
      markdown={markdown}
      autoFocus={autoFocus}
      onChange={(nextMarkdown, initialMarkdownNormalize) => {
        if (!initialMarkdownNormalize) {
          onChange(nextMarkdown);
        }
      }}
      plugins={[
        headingsPlugin(),
        listsPlugin(),
        quotePlugin(),
        thematicBreakPlugin(),
        linkPlugin(),
        linkDialogPlugin(),
        tablePlugin(),
        codeBlockPlugin({ defaultCodeBlockLanguage: "markdown" }),
        diffSourcePlugin({ viewMode: "rich-text", diffMarkdown: markdown }),
        markdownShortcutPlugin(),
        toolbarPlugin({
          toolbarContents: () => (
            <DiffSourceToggleWrapper>
              <UndoRedo />
              <Separator />
              <BlockTypeSelect />
              <BoldItalicUnderlineToggles />
              <CodeToggle />
              <Separator />
              <ListsToggle />
              <CreateLink />
              <InsertTable />
              <InsertThematicBreak />
            </DiffSourceToggleWrapper>
          ),
        }),
      ]}
    />
  );
}
