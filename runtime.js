var allow_submit = true;
console = { log: function (x) { call_python("log", x); } }
function Node(handle) { this.handle = handle; }
document = {
    querySelectorAll: function (s) {
        var handles = call_python("querySelectorAll", s);
        return handles.map(function (h) { return new Node(h) });
    }
}
Node.prototype.getAttribute = function (attr) {
    return call_python("getAttribute", this.handle, attr);
}

LISTENERS = {}

Node.prototype.addEventListener = function (type, listener) {
    if (!LISTENERS[this.handle]) LISTENERS[this.handle] = {};
    var dict = LISTENERS[this.handle];
    if (!dict[type]) dict[type] = [];
    var list = dict[type];
    list.push(listener);
}
Node.prototype.dispatchEvent = function (evt) {
    var type = evt.type;
    var handle = this.handle;
    var list = (LISTENERS[handle] && LISTENERS[handle][type]) || [];
    for (var i = 0; i < list.length; i++) {
        list[i].call(this, evt);
    }
    return evt.do_default;
}
function lengthCheck() {
    var name = this.getAttribute("name");
    var value = this.getAttribute("value");
    allow_submit = value.length <= 100;
    if (!allow_submit) {
        console.log("Input " + name + " has too much text.")
    }
}
var inputs = document.querySelectorAll("input");
for (var i = 0; i < inputs.length; i++) {
    inputs[i].addEventListener("keydown", lengthCheck);
}
Object.defineProperty(Node.prototype, 'innerHTML', {
    set: function (s) {
        call_python("innerHTML_set", this.handle, s.toString());
    }
});
var strong = document.querySelectorAll("strong")[0];

var form = document.querySelectorAll("form")[0];
if (form) {
    form.addEventListener("submit", function (e) {
        if (!allow_submit) e.preventDefault();
    });
}


function Event(type) {
    this.type = type
    this.do_default = true;
}

Event.prototype.preventDefault = function () {
    this.do_default = false;
}