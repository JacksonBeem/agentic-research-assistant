#!/usr/bin/env node
"use strict";

const fs = require("fs");
const path = require("path");
const {
  AlignmentType,
  BorderStyle,
  Document,
  Footer,
  Header,
  HeadingLevel,
  LevelFormat,
  Packer,
  PageNumber,
  Paragraph,
  ShadingType,
  Table,
  TableCell,
  TableOfContents,
  TableRow,
  TextRun,
  WidthType,
} = require("docx");

function usage() {
  console.log("Usage: node scripts/generate_docx.js <input_md_path> <output_docx_path> <audience>");
  console.log("Audience must be one of: technical, executive");
}

function parseFrontmatter(markdown) {
  if (!markdown.startsWith("---")) {
    return { metadata: {}, body: markdown };
  }
  const match = markdown.match(/^---\s*\n([\s\S]*?)\n---\s*\n?/);
  if (!match) {
    return { metadata: {}, body: markdown };
  }
  const metadata = {};
  const lines = match[1].split(/\r?\n/);
  for (const line of lines) {
    const idx = line.indexOf(":");
    if (idx === -1) {
      continue;
    }
    const key = line.slice(0, idx).trim();
    const value = line.slice(idx + 1).trim();
    metadata[key] = value;
  }
  return { metadata, body: markdown.slice(match[0].length) };
}

function splitSectionsByH2(markdownBody) {
  const lines = markdownBody.split(/\r?\n/);
  const sections = [];
  let current = { heading: "Overview", lines: [] };

  for (const line of lines) {
    if (line.startsWith("## ")) {
      sections.push(current);
      current = { heading: line.replace(/^##\s+/, "").trim(), lines: [] };
    } else {
      current.lines.push(line);
    }
  }
  sections.push(current);
  return sections.filter((section) => section.heading || section.lines.length);
}

function parseRows(rowLine) {
  return rowLine
    .split("|")
    .map((cell) => cell.trim())
    .filter((_, idx, arr) => !(idx === 0 && arr[idx] === "") && !(idx === arr.length - 1 && arr[idx] === ""));
}

function buildBlocks(lines) {
  const blocks = [];
  let paragraphLines = [];
  let listItems = [];
  let codeLines = [];
  let inCode = false;
  let tableRows = [];

  function flushParagraph() {
    if (paragraphLines.length > 0) {
      blocks.push({ type: "paragraph", text: paragraphLines.join(" ").trim() });
      paragraphLines = [];
    }
  }

  function flushList() {
    if (listItems.length > 0) {
      blocks.push({ type: "list", items: [...listItems] });
      listItems = [];
    }
  }

  function flushTable() {
    if (tableRows.length > 0) {
      blocks.push({ type: "table", rows: [...tableRows] });
      tableRows = [];
    }
  }

  for (const rawLine of lines) {
    const line = rawLine || "";
    const trimmed = line.trim();

    if (trimmed.startsWith("```")) {
      if (!inCode) {
        flushParagraph();
        flushList();
        flushTable();
        inCode = true;
        codeLines = [];
      } else {
        blocks.push({ type: "code", lines: [...codeLines] });
        codeLines = [];
        inCode = false;
      }
      continue;
    }

    if (inCode) {
      codeLines.push(line);
      continue;
    }

    if (/^\|.+\|$/.test(trimmed)) {
      flushParagraph();
      flushList();
      tableRows.push(parseRows(trimmed));
      continue;
    }

    if (tableRows.length > 0 && trimmed === "") {
      flushTable();
      continue;
    }

    if (/^###\s+/.test(trimmed)) {
      flushParagraph();
      flushList();
      flushTable();
      blocks.push({ type: "heading3", text: trimmed.replace(/^###\s+/, "").trim() });
      continue;
    }

    if (/^[-*+]\s+/.test(trimmed)) {
      flushParagraph();
      flushTable();
      listItems.push(trimmed.replace(/^[-*+]\s+/, "").trim());
      continue;
    }

    if (trimmed === "") {
      flushParagraph();
      flushList();
      flushTable();
      continue;
    }

    flushList();
    flushTable();
    paragraphLines.push(trimmed);
  }

  flushParagraph();
  flushList();
  flushTable();
  if (inCode && codeLines.length > 0) {
    blocks.push({ type: "code", lines: [...codeLines] });
  }
  return blocks;
}

function makeCodeParagraph(line, spacingAfter) {
  return new Paragraph({
    shading: { type: ShadingType.CLEAR, fill: "f4f4f4", color: "auto" },
    spacing: { before: 0, after: spacingAfter, line: 240 },
    children: [
      new TextRun({
        text: line.length === 0 ? " " : line,
        font: "Courier New",
        size: 16,
        color: "2d2d2d",
      }),
    ],
  });
}

function makeCalloutParagraph(text, accent) {
  return new Paragraph({
    style: "Callout",
    border: {
      left: { color: accent, size: 6, style: BorderStyle.SINGLE },
      top: { color: "d0d7e3", size: 1, style: BorderStyle.SINGLE },
      right: { color: "d0d7e3", size: 1, style: BorderStyle.SINGLE },
      bottom: { color: "d0d7e3", size: 1, style: BorderStyle.SINGLE },
    },
    shading: { type: ShadingType.CLEAR, fill: "f5f7fb", color: "auto" },
    spacing: { before: 180, after: 220, line: 336 },
    children: [new TextRun({ text })],
  });
}

function makeTable(rows) {
  const cleaned = rows.filter((row) => row.length > 0);
  if (cleaned.length === 0) {
    return null;
  }
  const isDivider = (row) => row.every((cell) => /^:?-{3,}:?$/.test(cell));
  const filtered = cleaned.filter((row, idx) => !(idx === 1 && isDivider(row)));
  const columnCount = Math.max(...filtered.map((row) => row.length));
  const contentWidth = 9360;
  const colWidth = Math.floor(contentWidth / Math.max(columnCount, 1));
  const columnWidths = Array.from({ length: columnCount }, () => colWidth);

  const tableRows = filtered.map((row, rowIdx) => {
    const normalized = [...row];
    while (normalized.length < columnCount) {
      normalized.push("");
    }

    return new TableRow({
      children: normalized.map((cellText) => {
        const fill = rowIdx === 0 ? "e8edf5" : rowIdx % 2 === 0 ? "ffffff" : "f5f7fb";
        return new TableCell({
          width: { size: colWidth, type: WidthType.DXA },
          shading: { type: ShadingType.CLEAR, fill, color: "auto" },
          borders: {
            top: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
            bottom: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
            left: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
            right: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
          },
          children: [
            new Paragraph({
              style: "BodyText",
              children: [
                new TextRun({
                  text: cellText || " ",
                  bold: rowIdx === 0,
                  color: "2d2d2d",
                }),
              ],
            }),
          ],
        });
      }),
    });
  });

  return new Table({
    width: { size: contentWidth, type: WidthType.DXA },
    columnWidths,
    rows: tableRows,
    borders: {
      top: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
      bottom: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
      left: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
      right: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
      insideHorizontal: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
      insideVertical: { style: BorderStyle.SINGLE, size: 1, color: "d0d7e3" },
    },
  });
}

async function generate(inputPath, outputPath, audience) {
  if (!fs.existsSync(inputPath)) {
    throw new Error(`Input markdown file not found: ${inputPath}`);
  }
  const rawMarkdown = fs.readFileSync(inputPath, "utf8");
  const { metadata, body } = parseFrontmatter(rawMarkdown);
  const sections = splitSectionsByH2(body);
  const accent = audience === "executive" ? "8a2c2c" : "2c4a8a";
  const bodySpacing = audience === "executive" ? 220 : 140;
  const title = metadata.title || path.basename(inputPath, ".md");
  const generated = metadata.generated || new Date().toISOString();

  const docChildren = [];

  docChildren.push(
    new Paragraph({
      style: "Heading1",
      alignment: AlignmentType.LEFT,
      children: [new TextRun({ text: title.toUpperCase(), color: "1a2744", bold: true })],
    })
  );
  docChildren.push(
    new Paragraph({
      style: "BodyText",
      spacing: { after: 220 },
      children: [new TextRun({ text: `Audience: ${audience}`, color: accent, bold: true })],
    })
  );
  docChildren.push(
    new Paragraph({
      style: "BodyText",
      spacing: { after: 280 },
      children: [new TextRun({ text: `Generated: ${generated}` })],
    })
  );
  docChildren.push(
    new Paragraph({
      border: { bottom: { color: "d0d7e3", style: BorderStyle.SINGLE, size: 6 } },
      spacing: { after: 280 },
      children: [new TextRun({ text: " " })],
    })
  );
  docChildren.push(new Paragraph({ children: [new TextRun({ text: " " })] }));
  docChildren.push(new Paragraph({ children: [new TextRun({ text: " " })] }));
  docChildren.push(new Paragraph({ children: [new TextRun({ text: " " })] }));
  docChildren.push(new Paragraph({ children: [], pageBreakBefore: true }));

  docChildren.push(
    new Paragraph({
      style: "Heading2",
      children: [new TextRun({ text: "Table of Contents", color: accent })],
    })
  );
  docChildren.push(
    new Paragraph({
      children: [
        new TableOfContents("Contents", {
          hyperlink: true,
          headingStyleRange: "1-3",
        }),
      ],
    })
  );
  docChildren.push(new Paragraph({ children: [], pageBreakBefore: true }));

  for (const section of sections) {
    if (section.heading && section.heading !== "Overview") {
      docChildren.push(
        new Paragraph({
          text: section.heading,
          style: "Heading2",
          heading: HeadingLevel.HEADING_2,
        })
      );
    }

    const blocks = buildBlocks(section.lines);
    for (const block of blocks) {
      if (block.type === "heading3") {
        docChildren.push(
          new Paragraph({
            text: block.text,
            style: "Heading3",
            heading: HeadingLevel.HEADING_3,
          })
        );
        continue;
      }

      if (block.type === "paragraph") {
        docChildren.push(
          new Paragraph({
            style: "BodyText",
            spacing: { after: bodySpacing, line: 336 },
            children: [new TextRun({ text: block.text })],
          })
        );
        continue;
      }

      if (block.type === "list") {
        for (const item of block.items) {
          docChildren.push(
            new Paragraph({
              style: "BodyText",
              numbering: { reference: "bullet-list", level: 0 },
              spacing: { after: 100, line: 336 },
              children: [new TextRun({ text: item })],
            })
          );
        }
        docChildren.push(new Paragraph({ children: [new TextRun({ text: " " })] }));
        continue;
      }

      if (block.type === "table") {
        const table = makeTable(block.rows);
        if (table) {
          docChildren.push(table);
          docChildren.push(new Paragraph({ children: [new TextRun({ text: " " })] }));
        }
        continue;
      }

      if (block.type === "code") {
        if (audience === "technical") {
          for (const line of block.lines) {
            docChildren.push(makeCodeParagraph(line, 60));
          }
          docChildren.push(new Paragraph({ children: [new TextRun({ text: " " })] }));
        } else {
          const preview = block.lines[0] ? block.lines[0].trim().slice(0, 120) : "Technical code excerpt.";
          docChildren.push(
            makeCalloutParagraph(`Technical implementation detail: ${preview || "Code excerpt available in technical report."}`, accent)
          );
        }
      }
    }
  }

  const document = new Document({
    styles: {
      paragraphStyles: [
        {
          id: "Heading1",
          name: "Heading 1",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: 64,
            bold: true,
            color: "1a2744",
            font: "Calibri",
          },
          paragraph: {
            spacing: { before: 0, after: 280 },
            outlineLevel: 0,
          },
        },
        {
          id: "Heading2",
          name: "Heading 2",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: 48,
            bold: true,
            color: accent,
            font: "Calibri",
          },
          paragraph: {
            spacing: { before: 220, after: 140 },
            outlineLevel: 1,
          },
        },
        {
          id: "Heading3",
          name: "Heading 3",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: 36,
            bold: true,
            color: accent,
            font: "Calibri",
          },
          paragraph: {
            spacing: { before: 180, after: 100 },
            outlineLevel: 2,
          },
        },
        {
          id: "BodyText",
          name: "Body Text",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: 22,
            color: "2d2d2d",
            font: "Calibri",
          },
          paragraph: {
            spacing: { line: 336, after: bodySpacing },
          },
        },
        {
          id: "Callout",
          name: "Callout",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: 22,
            color: "2d2d2d",
            font: "Calibri",
          },
          paragraph: {
            spacing: { before: 180, after: 220, line: 336 },
          },
        },
      ],
    },
    numbering: {
      config: [
        {
          reference: "bullet-list",
          levels: [
            {
              level: 0,
              format: LevelFormat.BULLET,
              text: "\uf0b7",
              alignment: AlignmentType.LEFT,
              style: {
                paragraph: {
                  indent: { left: 720, hanging: 360 },
                },
                run: {
                  font: "Symbol",
                },
              },
            },
          ],
        },
      ],
    },
    sections: [
      {
        properties: {
          page: {
            size: { width: 12240, height: 15840 },
            margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 },
          },
        },
        headers: {
          default: new Header({
            children: [
              new Paragraph({
                alignment: AlignmentType.LEFT,
                style: "BodyText",
                children: [new TextRun({ text: title })],
              }),
            ],
          }),
        },
        footers: {
          default: new Footer({
            children: [
              new Paragraph({
                alignment: AlignmentType.RIGHT,
                children: [new TextRun({ children: [PageNumber.CURRENT] })],
              }),
            ],
          }),
        },
        children: docChildren,
      },
    ],
  });

  const buffer = await Packer.toBuffer(document);
  fs.writeFileSync(outputPath, buffer);
}

async function main() {
  const args = process.argv.slice(2);
  if (args.length < 3) {
    usage();
    process.exit(0);
  }

  const [inputPath, outputPath, audience] = args;
  if (audience !== "technical" && audience !== "executive") {
    console.error("Audience must be 'technical' or 'executive'.");
    process.exit(1);
  }

  try {
    await generate(inputPath, outputPath, audience);
    process.exit(0);
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exit(1);
  }
}

main();
