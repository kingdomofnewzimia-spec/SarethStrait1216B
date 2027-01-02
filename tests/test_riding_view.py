"""Verify forward, side, rear, saddle and full-length views for every mount."""

import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


def test_riding_view():
    game = Path(__file__).resolve().parents[1] / "index.html"
    source = game.read_bytes().split(b"window.FirstPerson=(()=>{", 1)[1].decode()
    registry = source[source.index("const dorsalArt="):source.index("let mount=ridingMount")]

    def shader(name):
        return source.split(f"const {name}=", 1)[1].split("`", 2)[1]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            page = browser.new_page()
            page.add_script_tag(content="const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));" + registry)
            results = page.evaluate("""async ([common,quad,frag])=>{
                    const c=document.createElement('canvas');c.width=192;c.height=112;
                    const gl=c.getContext('webgl2');
                    const p=gl.createProgram();
                    for(const [t,code] of [[gl.VERTEX_SHADER,quad],[gl.FRAGMENT_SHADER,frag]]){
                        const sh=gl.createShader(t);gl.shaderSource(sh,common+code);gl.compileShader(sh);
                        if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
                        gl.attachShader(p,sh)
                    }
                    gl.linkProgram(p);gl.useProgram(p);
                    const loc=n=>gl.getUniformLocation(p,n);
                    gl.uniform2f(loc('course'),0,-1);gl.uniform2f(loc('tilt'),1,0);gl.uniform2f(loc('lens'),.865,.5);
                    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);
                    gl.uniform2f(loc('size'),c.width,c.height);
                    gl.uniform1i(loc('backArt'),1);
                    const textures={},bodies={};
                    for(const [registry,images] of [[ridingArt,textures],[dorsalArt,bodies]])
                    for(const [name,src] of Object.entries(registry)){
                        const im=new Image();im.src=src;await im.decode();
                        gl.bindTexture(gl.TEXTURE_2D,images[name]=gl.createTexture());
                        for(const axis of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])
                            gl.texParameteri(gl.TEXTURE_2D,axis,gl.CLAMP_TO_EDGE);
                        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,im);
                        gl.generateMipmap(gl.TEXTURE_2D);
                    }
                    const out=[];
                    for(const mountSource of ['starter','stable'])for(let i=0;i<30;i++){
                        const m=ridingMount({mountSource,mountName:'duplicate',mountIndex:17,starterMountIndex:i,stableMountIndex:i});
                        gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,bodies[m.back]);
                        gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,textures[m.art]);
                        for(const k of ['coat','trim','fit','tone','rigging','shoulder'])
                            gl['uniform'+m[k].length+'fv'](loc(k),m[k]);
                        const data=new Uint8Array(c.width*c.height*4);
                        const frames=[];
                        const down=-Math.PI/2;
                        for(const [angle,pitch,high] of [[0,0,0],[Math.PI/2,0,0],[Math.PI,-1,0],[0,down,0],[0,down,1]]){
                            gl.uniform2f(loc('tilt'),Math.cos(pitch),Math.sin(pitch));
                            gl.uniform1f(loc('overhead'),high);
                            gl.uniform2f(loc('fwd'),Math.sin(angle),-Math.cos(angle));
                            gl.clear(gl.COLOR_BUFFER_BIT);gl.drawArrays(gl.TRIANGLES,0,3);
                            gl.readPixels(0,0,c.width,c.height,gl.RGBA,gl.UNSIGNED_BYTE,data);
                            let area=0,sum=0;
                            for(let n=0;n<data.length;n+=4)if(data[n+3]>100){area++;sum+=data[n]+data[n+1]+data[n+2]}
                            const center=data[(56*192+96)*4+3];
                            frames.push([area,sum,center])
                        }
                        out.push([m.id,m.art,...frames,m.canopy])
                    }
                    if(gl.getError())throw Error('GPU error');
                    return out
                }""", [shader("common"), shader("quad"), shader("saddleFrag")])
        finally:
            browser.close()

    expected = (["camel"]*10 + ["wool"]*10 + ["talren"]*10 +
                ["courser"]*14 + ["camel"]*6 + ["talren"]*3 +
                ["wool"]*2 + ["buffalo"]*2 + ["mammoth"]*3)
    assert len(results) == 60
    # Identical species must still show coat and tack variation.
    for art in set(expected):
        assert len({row[2][1] for row in results if row[1] == art}) > 1, art
    covered = {8, 14, 15, 16, 17, 18, 19, 25, 26, 27, 28, 29}
    for index, (key, kind, forward, side, back, seat, full, canopy) in enumerate(results):
        prefix = "starter-" if index < 30 else "stable-"
        assert key == prefix + str(index % 30)
        assert canopy == (index - 30 in covered), key
        assert kind == expected[index], key
        assert 300 < forward[0] < 4800, key
        assert side[0] == 0, key
        assert back[0] > 1000 and back[2] > 240, (key, back)
        assert seat[0] > 4000 and seat[2] > 240, (key, seat)
        assert 450 < full[0] < 3800 and full[2] > 240, (key, full)


if __name__ == "__main__":
    test_riding_view()
