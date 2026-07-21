import os
import sys
import urllib.parse
import tkinter
import tkinter.font
import dukpy

from url_class import URL
from dom import tree_to_list, HTMLParser, Element, Text
from js import JSContext
from css import CSSParser, style, cascade_priority
from layout import DocumentLayout, WIDTH, HEIGHT, VSTEP, SCROLL_STEP
from draw import paint_tree
from chrome import Chrome
from fonts import get_font

dirname = os.path.dirname(__file__)
css_path = os.path.join(dirname, "browser.css")
with open(css_path, "r", encoding="utf-8") as f:
    DEFAULT_STYLE_SHEET = CSSParser(f.read()).parse()

class Browser:
    def __init__(self):
        self.tabs = []
        self.active_tab = None

        self.window = tkinter.Tk()
        self.canvas = tkinter.Canvas(
            self.window,
            width=WIDTH,
            height=HEIGHT,
            bg="white",
        )
        self.canvas.pack()
        self.focus = None
        self.chrome = Chrome(self)   

        self.window.bind("<Down>", self.handle_down)
        self.window.bind("<Up>", self.handle_up)

        self.window.bind("<Button-1>", self.handle_click)
        self.window.bind("<Key>", self.handle_key)
        self.window.bind("<Return>", self.handle_enter)

    def handle_down(self, e):
        if not self.active_tab:
            return
        self.active_tab.scrolldown()
        self.draw()

    def handle_up(self, e):
        if not self.active_tab:
            return
        self.active_tab.scrollup()
        self.draw()

    def handle_enter(self, e):
        self.chrome.enter()
        self.draw()

    def handle_key(self, e):
        if len(e.char) == 0: return
        if not (0x20 <= ord(e.char) < 0x7f): return
        if self.chrome.keypress(e.char):
            self.draw()
        elif self.focus == "content":
            self.active_tab.keypress(e.char)
            self.draw()

    def handle_click(self, e):
        if e.y < self.chrome.bottom:
            self.focus = None
            self.chrome.click(e.x, e.y)
        else:
            self.focus = "content"
            self.chrome.blur()
            if self.active_tab:
                tab_y = e.y - self.chrome.bottom
                self.active_tab.click(e.x, tab_y)
        self.draw()

    def draw(self):
        self.canvas.delete("all")
        if not self.active_tab:
            return
        self.active_tab.draw(self.canvas, self.chrome.bottom)
        for cmd in self.chrome.paint():
            cmd.execute(0, self.canvas)

    def new_tab(self, url):
        new_tab = Tab(HEIGHT - self.chrome.bottom)
        new_tab.load(url)
        self.active_tab = new_tab
        self.tabs.append(new_tab)
        self.draw()


class Tab:
    def __init__(self, tab_height):
        self.scroll = 0
        self.url = None
        self.tab_height = tab_height
        self.history = []
        self.focus = None
        self.js = None
        self.nodes = None
        self.rules = []
        self.document = None
        self.display_list = []

    def draw(self, canvas, offset):
        for cmd in self.display_list:
            if cmd.rect.top > self.scroll + self.tab_height:
                continue
            if cmd.rect.bottom < self.scroll: continue
            cmd.execute(self.scroll - offset, canvas)

    def submit_form(self, elt):
        if self.js.dispatch_event("submit", elt): return 
        inputs = [node for node in tree_to_list(elt, [])
                  if isinstance(node, Element)
                  and node.tag == "input"
                  and "name" in node.attributes]
        body = ""
        for input in inputs:
            name = urllib.parse.quote(input.attributes["name"])
            value = urllib.parse.quote(input.attributes.get("value", ""))
            body += "&" + name + "=" + value
        body = body[1:]
        url = self.url.resolve(elt.attributes["action"])
        self.load(url, body)

    def load(self, url, payload=None):
        body = url.request(payload)
        self.url = url
        self.history.append(url)
        self.nodes = HTMLParser(body).parse()
        self.js = JSContext(self)

        rules = DEFAULT_STYLE_SHEET.copy()
        scripts = [node.attributes["src"] for node
                   in tree_to_list(self.nodes, [])
                   if isinstance(node, Element)
                   and node.tag == "script"
                   and "src" in node.attributes]
        links = [
            node.attributes["href"]
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element)
            and node.tag == "link"
            and node.attributes.get("rel") == "stylesheet"
            and "href" in node.attributes
        ]
        
        for link in links:
            style_url = url.resolve(link)
            try:
                css = style_url.request()
            except:
                continue
            rules.extend(CSSParser(css).parse())
        for script in scripts:
            script_url = url.resolve(script)
            try:
                script_body = script_url.request()
            except:
                continue
            self.js.run(script_url, script_body)
        self.rules = rules
        style(self.nodes, sorted(rules, key=cascade_priority))
        self.document = DocumentLayout(self.nodes)
        self.document.layout()
        self.display_list = []
        paint_tree(self.document, self.display_list)
        self.render()

    def scrolldown(self):
        max_y = max(
            self.document.height + 2 * VSTEP - self.tab_height, 0)
        self.scroll = min(self.scroll + SCROLL_STEP, max_y)

    def scrollup(self):
        self.scroll = max(self.scroll - SCROLL_STEP, 0)

    def go_back(self):
        if len(self.history) > 1:
            self.history.pop()
            back = self.history.pop()
            self.load(back)
    
    def click(self, x, y):
        if self.focus:
            self.focus.is_focused = False
        y += self.scroll
        self.focus = None
        objs = [obj for obj in tree_to_list(self.document, [])
        if obj.x <= x < obj.x + obj.width
        and obj.y <= y < obj.y + obj.height]
        if not objs: return
        elt = objs[-1].node
        while elt:
            if isinstance(elt, Text):
                pass
            elif elt.tag == "a" and "href" in elt.attributes:
                if self.js.dispatch_event("click", elt): return
                url = self.url.resolve(elt.attributes["href"])
                return self.load(url)
            elif elt.tag == "input":
                if self.js.dispatch_event("click", elt): return
                elt.attributes["value"] = ""
                self.focus = elt
                elt.is_focused = True
                return self.render()
            elif elt.tag == "button":
                if self.js.dispatch_event("click", elt): return 
                while elt:
                    if elt.tag == "form" and "action" in elt.attributes:
                        return self.submit_form(elt)
                    elt = elt.parent
            elt = elt.parent
        self.render()
    
    def render(self):
        style(self.nodes, sorted(self.rules, key=cascade_priority))
        self.document = DocumentLayout(self.nodes)
        self.document.layout()
        self.display_list = []
        paint_tree(self.document, self.display_list)
    
    def keypress(self, char):
        if self.focus:
            if self.js.dispatch_event("keydown", self.focus): return
            self.focus.attributes["value"] += char
            self.render()

if __name__ == "__main__":
    # If no URL is provided, open a default one
    default_url = "https://browser.engineering/"
    url_to_open = sys.argv[1] if len(sys.argv) > 1 else default_url
    Browser().new_tab(URL(url_to_open))
    tkinter.mainloop()
