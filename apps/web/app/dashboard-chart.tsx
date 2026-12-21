

import {useState} from "react"
import type {Version} from "./api"
import {StudioIcon} from "./studio-icon"
export function snapshotChanges(versions:Version[]){
return versions.filter(v=>v.change_inventory?.previous_version_id).sort((a,b)=>a.published_at.localeCompare(b.published_at)).map(v=>{
const files=v.change_inventory?.files;
return {label:(v.snapshot_hash||v.commit_sha).slice(0,6),primary:files?.modified.length??0,secondary:(files?.added.length??0)+(files?.removed.length??0)}
})
}

