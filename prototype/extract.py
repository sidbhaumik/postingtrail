"""Bounded text extraction for trusted synthetic policy files."""
from io import BytesIO
from zipfile import ZipFile
import sys


def extract(data, fmt):
    if len(data)>2*1024*1024:
        raise ValueError('Maximum file size is 2 MiB.')
    if fmt=='pdf':
        from pypdf import PdfReader
        pdf=PdfReader(BytesIO(data))
        if pdf.is_encrypted or not 1<=len(pdf.pages)<=40:
            raise ValueError('Use an unencrypted PDF of up to 40 pages.')
        pages=[(page.extract_text() or '').strip() for page in pdf.pages]
        if not all(pages):
            raise ValueError('Each PDF page needs selectable text. Run OCR on scans first.')
        title=pages[0].splitlines()[0][:160]
        return '# '+title+'\n'+'\n'.join(f'## Page {n}\n{text}' for n,text in enumerate(pages,1))
    if fmt!='docx':
        raise ValueError('Unsupported document type.')
    from docx import Document
    from docx.table import Table
    with ZipFile(BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist())>16*1024*1024:
            raise ValueError('Expanded Word file exceeds 16 MiB.')
    sections=[]
    title=None
    heading='Guidance'
    body=[]
    for item in Document(BytesIO(data)).iter_inner_content():
        if isinstance(item,Table):
            body.extend(' | '.join(c.text.strip() for c in row.cells) for row in item.rows)
            continue
        text=item.text.strip()
        if not text:
            continue
        if title is None:
            title=text
        elif item.style and item.style.name.startswith('Heading'):
            if body:
                sections.append((heading,body))
            heading,body=text,[]
        else:
            body.append(text)
    if body:
        sections.append((heading,body))
    if not title or not sections:
        raise ValueError('Word needs a title and readable body text.')
    return '# '+title+'\n'+'\n'.join('## '+h+'\n'+'\n'.join(b) for h,b in sections)


if __name__=='__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(10,10))
    try:
        text=extract(sys.stdin.buffer.read(),sys.argv[1])
        if len(text.encode())>32768:
            raise ValueError('Extracted text exceeds 32 KiB.')
        print(text,end='')
    except Exception as exc:
        print(str(exc) if isinstance(exc,ValueError) else 'Unreadable or invalid file.',file=sys.stderr)
        sys.exit(1)
