# Snapshot from a temporary model. Replace 472 only after verifying a new, disposable tab.
m=Sketchup.active_model
raise 'wrong tab' unless m.object_id==472 && m.path.empty? && !m.modified? && m.entities.length==1
m.start_operation('CTX reference',true)
d=m.definitions.add('CTXverify')
d.entities.add_face([0,0,0],[10,0,0],[10,10,0],[0,10,0])
g=m.entities.add_group
g.transform!(Geom::Transformation.translation([100,0,0]))
c=g.entities.add_instance(d,Geom::Transformation.translation([20,30,0])*Geom::Transformation.rotation(ORIGIN,Z_AXIS,30.degrees)*Geom::Transformation.scaling(2,1.5,1))
s=g.entities.add_instance(d,Geom::Transformation.translation([65,30,0]))
t=g.transformation*c.transformation
points=[[0,5,0],[10,5,0]].map{|p| Geom::Point3d.new(p).transform(t)}
m.commit_operation
result=[]
begin
 m.active_path=[g,c]
 [[[0,5,0],[10,5,0]],points].each do |pair|
  m.start_operation('CTX cut',true)
  begin
   e=m.active_entities.add_line(*pair)
   result << [e.vertices.map{|v|v.position.to_a.map(&:to_f)}, d.entities.grep(Sketchup::Face).map{|f|f.area},d.entities.grep(Sketchup::Edge).size,s.definition.entities.grep(Sketchup::Face).size]
  ensure
   m.abort_operation
  end
 end
ensure
 m.active_path=nil
end
[result,d.entities.length,m.selection.length].inspect
