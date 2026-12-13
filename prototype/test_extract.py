import unittest
import base64
from io import BytesIO
from docx import Document
from reportlab.pdfgen.canvas import Canvas
from management import preview

def fixture(fmt):
    stream=BytesIO()
    if fmt=='pdf':
        pdf=Canvas(stream)
        for line in ('Handover procedure','Obtain supervisor confirmation'):
            pdf.drawString(50,700,line)
            pdf.showPage()
        pdf.save()
    else:
        doc=Document()
        doc.add_heading('Handover procedure',0)
        doc.add_heading('Ownership',1)
        doc.add_paragraph('Obtain supervisor confirmation')
        doc.add_table(1,1).cell(0,0).text='Duty manager'
        doc.save(stream)
    return stream.getvalue()


class Parsing(unittest.TestCase):
    def parse(self,fmt,data):
        return preview(dict(doc='DOC-401',effective='2026-12-13',format=fmt,
                            binary=base64.b64encode(data).decode()),[])

    def test_pdf(self):
        parts=self.parse('pdf',fixture('pdf'))
        self.assertEqual(parts[1]['heading'],'Page 2')
        self.assertIn('supervisor',parts[1]['body'])

    def test_docx(self):
        parts=self.parse('docx',fixture('docx'))
        self.assertEqual(parts[0]['heading'],'Ownership')
        self.assertIn('Duty manager',parts[0]['body'])

    def test_invalid(self):
        for fmt in ['pdf','docx']:
            with self.assertRaises(ValueError):
                self.parse(fmt,b'invalid')
