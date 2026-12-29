export default function EditorialPreference({value,onChange}:{value?:string;onChange?:(value:string)=>void}) {
  return <label className="col-span-2">Moment preference
    <select name="preference" value={value} onChange={e=>onChange?.(e.target.value)}>
      <option value="balanced">Balanced · match the conversation</option>
      <option value="interview">Interview · question and complete answer</option>
      <option value="challenge">Get back to work · short, direct challenge</option>
      <option value="contrast">99% quit · unexpected contrast</option>
      <option value="journey">Never about running · personal turning point</option>
      <option value="lesson">One skill · practical lesson</option>
    </select>
    <small className="block text-muted-foreground">Changes how moments are ranked. Editing style and duration still control the cut.</small>
  </label>
}
