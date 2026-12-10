from app.intelligence.jsx_navigation import jsx_links
from app.intelligence.legacy_screen_walkthrough import legacy_screen
from app.intelligence.screen_observations import route_screens
from app.intelligence.screen_walkthrough import component_binding, parse_screen


def test_old_route_and_matching_literal_link_are_indexed_in_js():
    source = """
import { Route, Link } from 'react-router-dom';
import NewItem from './NewItem';
const links = props => {
  if (props.currentUser) return <Link to="/new"><i />&nbsp;New Item</Link>;
};
const page = <Route path="/new" component={NewItem}/>;
"""
    assert [(x["route"], x["component"]) for x in route_screens("App.js", source)] == [
        ("/new", "NewItem")
    ]
    links = jsx_links("App.js", source)
    assert [(x["label"], x["route"], x["visibility"]) for x in links] == [
        ("New Item", "/new", "current-user")
    ]
    paths, name = component_binding("App.js", parse_screen("App.js", source), "NewItem")
    assert "NewItem.js" in paths and name == "default"


def test_class_action_follows_two_requests_and_matches_response_state():
    screen = """
import api from './client';
import { SAVED_ITEM } from './constants';
const mapDispatchToProps = dispatch => ({
  onSave: payload => dispatch({type: SAVED_ITEM, payload})
});
class Item extends React.Component {
  constructor() {
    super();
    this.save = e => {
      const p = this.props.itemId ? api.Items.update(this.props.itemId) : api.Items.create();
      this.props.onSave(p);
    };
  }
  render() {
    return <><input placeholder="Item title" onChange={this.change}/>
      <button onClick={this.save}>Save item</button></>;
  }
}
export default connect(null, mapDispatchToProps)(Item);
"""
    client = """
const requests = { post: u => fetcher.post(u), put: u => fetcher.put(u) };
const Items = { create: () => requests.post('/items'), update: id => requests.put(`/items/${id}`) };
export default { Items };
"""
    reducer = """
import { SAVED_ITEM } from './constants';
export default function reducer(state, action) {
  switch(action.type) {
    case SAVED_ITEM: return {...state, redirectTo: `/items/${action.payload.id}`};
  }
}
"""
    result = legacy_screen(
        parse_screen("Item.js", screen),
        "Item.js",
        "default",
        lambda paths: ("client.js", client) if "client.js" in paths else None,
        lambda token: [("reducer.js", reducer)] if token == "SAVED_ITEM" else [],
    )
    assert result["fields"][0]["label"] == "Item title"
    action = result["actions"][0]
    assert action["label"] == "Save item"
    assert [
        (x["method"], x["target"], x["condition"]["when_present"]) for x in action["requests"]
    ] == [("PUT", "/items/${id}", True), ("POST", "/items", False)]
    assert action["outcomes"][0]["detail"] == "/items/${action.payload.id}"
