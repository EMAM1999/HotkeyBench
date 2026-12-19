^!m::RunClip("key2key")   ; CTRL+ALT+M
^!c::RunClip("calculate") ; CTRL+ALT+C
^!t::RunClip("translate") ; CTRL+ALT+T
^!q::RunClip("qr_code") ; CTRL+ALT+Q
^!p::RunClip("help") ; CTRL+ALT+p
^!h::Hibernate() ; CTRL+ALT+H


RunClip(action) {
    Send("^c")              ; Cut the text
    ClipWait()              ; Wait clipboard
    ; Run python script
    RunWait('python.exe "' A_ScriptDir '\.text_modifier\text_modifier_action.py" "' action '"', , "hide")
    ClipWait()              ; Wait clipboard
    Send(A_Clipboard)       ; Paste the result
}


; Hibernate the system
Hibernate() {
    DllCall("PowrProf\SetSuspendState", "Int", 1, "Int", 0, "Int", 0)
}

RunWin(action) {
    ; Run python script
    RunWait('python.exe "' A_ScriptDir '\.text_modifier\win_action.py" "' action '"', , "Hide")
}
