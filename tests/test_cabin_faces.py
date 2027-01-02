"""Render the game's actual cabin shader with a distinct colour on each face."""

import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


def test_cabin_faces():
    game = Path(__file__).resolve().parents[1] / "index.html"
    source = game.read_bytes().split(b"window.FirstPerson=(()=>{", 1)[1].decode()

    def shader(name):
        return source.split(f"const {name}=", 1)[1].split("`", 2)[1]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            page = browser.new_page()
            views = page.evaluate("""([common, vertex, fragment]) => {
                const canvas = document.createElement('canvas');
                canvas.width = canvas.height = 1;
                const gl = canvas.getContext('webgl2');
                const p = gl.createProgram();
                for (const [type, code] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
                    const sh = gl.createShader(type);
                    gl.shaderSource(sh, common + code);
                    gl.compileShader(sh);
                    if (!gl.getShaderParameter(sh,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh));
                    gl.attachShader(p, sh);
                }
                gl.linkProgram(p);
                if (!gl.getProgramParameter(p,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
                gl.useProgram(p);
                const loc = name => gl.getUniformLocation(p, name);
                const backgrounds = {
                    windowWall: [0,255,0], entryWall: [120,20,20], leftWall: [30,110,150],
                    rightWall: [140,100,70], finishes: [90,70,60]
                };
                for (const [i, [name, color]] of Object.entries(backgrounds).entries()) {
                    gl.activeTexture(gl.TEXTURE0+i);
                    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
                    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,
                        new Uint8Array([...color,255]));
                    gl.uniform1i(loc(name),i);
                }
                gl.clearColor(1,0,1,1);
                gl.enable(gl.BLEND);
                gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
                const result = {};
                for (const [mode, course] of [['train', 0], ['air', 1.25], ['ferry', -2.6]]) {
                    gl.uniform2f(loc('course'), Math.sin(course), -Math.cos(course));
                    gl.uniform1f(loc('rail'), +(mode === 'train'));
                    gl.uniform1f(loc('air'), +(mode === 'air'));
                    const faces = [];
                    for (let i=0; i<6; i++) {
                        const yaw = course + i * Math.PI/2;
                        gl.uniform2f(loc('fwd'), Math.sin(yaw), -Math.cos(yaw));
                        gl.uniform2f(loc('tilt'), +(i<4), i===4 ? 1 : i===5 ? -1 : 0);
                        gl.clear(gl.COLOR_BUFFER_BIT);
                        gl.drawArrays(gl.TRIANGLES,0,3);
                        const pixel = new Uint8Array(4);
                        gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
                        faces.push(Array.from(pixel.slice(0,3)));
                    }
                    result[mode] = faces;
                }
                if (gl.getError() !== gl.NO_ERROR) throw Error('WebGL draw failed');
                return result;
            }""", [shader("common"), shader("quad"), shader("cabinFrag")])
            # Only the right-hand side can reveal the magenta landscape on any heading.
            for mode, faces in views.items():
                openings = [i for i, rgb in enumerate(faces) if rgb == [255, 0, 255]]
                assert openings == [1], (mode, faces)
                assert len(set(map(tuple, faces[:4]))) == 4, (mode, faces)
        finally:
            browser.close()


if __name__ == "__main__":
    test_cabin_faces()
